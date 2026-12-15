package modules

import (
	"bytes"
	"crypto/sha1"
	"crypto/sha256"
	"encoding/base64"
	"encoding/binary"
	"encoding/hex"
	"errors"
	"fmt"
	"strings"
	"time"
)

// What the apt keyring checks need from an OpenPGP keyring (RFC 9580) is
// small: which certificates it holds, and whether each one's own
// self-signatures still vouch for it. Reading that here rather than asking
// gpg matters because apt no longer pulls gpg in: from Debian trixie on it
// verifies with sqv, which has no way to list a keyring.
//
// Signatures are read, not verified. A keyring under /etc/apt/keyrings is
// only as trustworthy as root anyway, and apt verifies for real when it uses
// one.

const armorFooter = "-----END PGP PUBLIC KEY BLOCK-----"

const (
	tagSignature     = 2
	tagPublicKey     = 6
	tagUserID        = 13
	tagPublicSubkey  = 14
	tagUserAttribute = 17
)

type certificate struct {
	fingerprint string
	expires     time.Time // zero when the key never expires
	revoked     bool
}

func (c certificate) live(now time.Time) bool {
	return !c.revoked && (c.expires.IsZero() || c.expires.After(now))
}

// parseCertificates reads every certificate in a keyring, armored (any number
// of concatenated blocks) or binary. Malformed packet framing is an error. A
// primary key with no self-signature, or of a version older than 4, is
// skipped, as neither gpg nor sqv will use it.
func parseCertificates(data []byte) ([]certificate, error) {
	if isArmoredKey(data) {
		bin, err := dearmor(data)
		if err != nil {
			return nil, err
		}
		data = bin
	}
	packets, err := readPackets(data)
	if err != nil {
		return nil, err
	}

	var certs []certificate
	var cur *certState
	onPrimary := false
	flush := func() {
		if cur != nil && (cur.direct.seen || cur.binding.seen) {
			certs = append(certs, cur.certificate())
		}
		cur = nil
	}
	for _, p := range packets {
		switch p.tag {
		case tagPublicKey:
			flush()
			cur = newCertState(p.body)
			onPrimary = true
		case tagUserID, tagUserAttribute:
			onPrimary = true
		case tagPublicSubkey:
			onPrimary = false
		case tagSignature:
			if cur != nil && onPrimary {
				cur.addSignature(p.body)
			}
		}
	}
	flush()
	return certs, nil
}

// certState accumulates the self-signatures on one primary key. As in gpg, a
// nonzero expiry on the newest direct-key signature wins, and otherwise the
// newest user ID binding sets it: archive keys commonly add direct-key
// signatures later that carry only a revocation key and say nothing about
// expiry.
type certState struct {
	fpr     []byte
	keyID   []byte
	created time.Time
	direct  selfSig
	binding selfSig
	revoked bool
}

type selfSig struct {
	seen      bool
	created   time.Time
	expiresIn uint32
}

func (s *selfSig) update(sig signature) {
	if !s.seen || !sig.created.Before(s.created) {
		*s = selfSig{seen: true, created: sig.created, expiresIn: sig.keyExpires}
	}
}

func newCertState(body []byte) *certState {
	if len(body) < 6 {
		return nil
	}
	var h []byte
	var keyID []byte
	switch body[0] {
	case 4:
		sum := sha1.New()
		sum.Write([]byte{0x99, byte(len(body) >> 8), byte(len(body))})
		sum.Write(body)
		h = sum.Sum(nil)
		keyID = h[len(h)-8:]
	case 5, 6:
		prefix := byte(0x9a)
		if body[0] == 6 {
			prefix = 0x9b
		}
		sum := sha256.New()
		sum.Write([]byte{prefix})
		sum.Write(binary.BigEndian.AppendUint32(nil, uint32(len(body))))
		sum.Write(body)
		h = sum.Sum(nil)
		keyID = h[:8]
	default:
		return nil
	}
	return &certState{
		fpr:     h,
		keyID:   keyID,
		created: time.Unix(int64(binary.BigEndian.Uint32(body[1:5])), 0),
	}
}

func (c *certState) certificate() certificate {
	cert := certificate{
		fingerprint: strings.ToUpper(hex.EncodeToString(c.fpr)),
		revoked:     c.revoked,
	}
	expiresIn := c.direct.expiresIn
	if expiresIn == 0 {
		expiresIn = c.binding.expiresIn
	}
	if expiresIn != 0 {
		cert.expires = c.created.Add(time.Duration(expiresIn) * time.Second)
	}
	return cert
}

func (c *certState) addSignature(body []byte) {
	sig, ok := parseSignature(body)
	if !ok || !c.issued(sig) {
		return
	}
	switch {
	case sig.sigType == 0x20:
		c.revoked = true
	case sig.sigType == 0x1f:
		c.direct.update(sig)
	case sig.sigType >= 0x10 && sig.sigType <= 0x13:
		c.binding.update(sig)
	}
}

func (c *certState) issued(sig signature) bool {
	if sig.issuerFpr != nil {
		return bytes.Equal(sig.issuerFpr, c.fpr)
	}
	return sig.issuerKeyID != nil && bytes.Equal(sig.issuerKeyID, c.keyID)
}

type signature struct {
	sigType     byte
	created     time.Time
	keyExpires  uint32
	issuerFpr   []byte
	issuerKeyID []byte
}

// parseSignature reads the parts of a v4, v5 or v6 signature packet the
// certificate checks use. Older versions carry no subpackets to read.
func parseSignature(body []byte) (signature, bool) {
	var sig signature
	if len(body) < 4 {
		return sig, false
	}
	countLen := 2
	switch body[0] {
	case 4, 5:
	case 6:
		countLen = 4
	default:
		return sig, false
	}
	sig.sigType = body[1]
	rest := body[4:]

	hashed, rest, ok := subpacketArea(rest, countLen)
	if !ok {
		return sig, false
	}
	unhashed, _, ok := subpacketArea(rest, countLen)
	if !ok {
		return sig, false
	}
	if !sig.readSubpackets(hashed, true) || !sig.readSubpackets(unhashed, false) {
		return sig, false
	}
	return sig, true
}

func subpacketArea(b []byte, countLen int) (area, rest []byte, ok bool) {
	if len(b) < countLen {
		return nil, nil, false
	}
	var n uint64
	if countLen == 2 {
		n = uint64(binary.BigEndian.Uint16(b))
	} else {
		n = uint64(binary.BigEndian.Uint32(b))
	}
	b = b[countLen:]
	if n > uint64(len(b)) {
		return nil, nil, false
	}
	return b[:n], b[n:], true
}

// readSubpackets records the subpackets of interest. Creation and expiry
// count only from the hashed area, which the signature covers; the issuer
// is a hint that old keys often leave unhashed.
func (sig *signature) readSubpackets(b []byte, hashed bool) bool {
	for len(b) > 0 {
		var n uint64
		switch o := b[0]; {
		case o < 192:
			n, b = uint64(o), b[1:]
		case o < 255:
			if len(b) < 2 {
				return false
			}
			n, b = uint64(o-192)<<8+uint64(b[1])+192, b[2:]
		default:
			if len(b) < 5 {
				return false
			}
			n, b = uint64(binary.BigEndian.Uint32(b[1:5])), b[5:]
		}
		if n == 0 || n > uint64(len(b)) {
			return false
		}
		typ, data := b[0]&0x7f, b[1:n]
		b = b[n:]

		switch {
		case typ == 2 && hashed && len(data) == 4:
			sig.created = time.Unix(int64(binary.BigEndian.Uint32(data)), 0)
		case typ == 9 && hashed && len(data) == 4:
			sig.keyExpires = binary.BigEndian.Uint32(data)
		case typ == 16 && len(data) == 8:
			sig.issuerKeyID = data
		case typ == 33 && len(data) > 1:
			sig.issuerFpr = data[1:]
		}
	}
	return true
}

type packet struct {
	tag  byte
	body []byte
}

func readPackets(data []byte) ([]packet, error) {
	var packets []packet
	for len(data) > 0 {
		b := data[0]
		if b&0x80 == 0 {
			return nil, errors.New("not an OpenPGP packet")
		}
		var tag byte
		var n uint64
		var hdr int
		if b&0x40 != 0 {
			tag = b & 0x3f
			if len(data) < 2 {
				return nil, errors.New("truncated packet header")
			}
			switch o := data[1]; {
			case o < 192:
				n, hdr = uint64(o), 2
			case o < 224:
				if len(data) < 3 {
					return nil, errors.New("truncated packet header")
				}
				n, hdr = uint64(o-192)<<8+uint64(data[2])+192, 3
			case o == 255:
				if len(data) < 6 {
					return nil, errors.New("truncated packet header")
				}
				n, hdr = uint64(binary.BigEndian.Uint32(data[2:6])), 6
			default:
				return nil, errors.New("partial-length packet in a keyring")
			}
		} else {
			tag = (b >> 2) & 0x0f
			switch b & 3 {
			case 0:
				hdr = 2
			case 1:
				hdr = 3
			case 2:
				hdr = 5
			case 3:
				hdr = 1
			}
			if len(data) < hdr {
				return nil, errors.New("truncated packet header")
			}
			switch hdr {
			case 2:
				n = uint64(data[1])
			case 3:
				n = uint64(binary.BigEndian.Uint16(data[1:3]))
			case 5:
				n = uint64(binary.BigEndian.Uint32(data[1:5]))
			case 1:
				n = uint64(len(data) - 1)
			}
		}
		if n > uint64(len(data)-hdr) {
			return nil, fmt.Errorf("truncated packet (tag %d)", tag)
		}
		packets = append(packets, packet{tag: tag, body: data[hdr : hdr+int(n)]})
		data = data[hdr+int(n):]
	}
	return packets, nil
}

// dearmor decodes every public key block in data and concatenates their
// packets, which is how a binary keyring holding the same certificates reads.
func dearmor(data []byte) ([]byte, error) {
	var out []byte
	lines := strings.Split(string(data), "\n")
	for i := 0; i < len(lines); i++ {
		if strings.TrimSpace(lines[i]) != armorHeader {
			continue
		}
		var b64 strings.Builder
		closed := false
		for i++; i < len(lines); i++ {
			line := strings.TrimSpace(lines[i])
			if line == armorFooter {
				closed = true
				break
			}
			// Armor headers ("Comment: ...") and the blank line after them
			// hold no data, and the "=" line is a CRC that RFC 9580 says not
			// to check.
			if line == "" || strings.Contains(line, ":") || strings.HasPrefix(line, "=") {
				continue
			}
			b64.WriteString(line)
		}
		if !closed {
			return nil, errors.New("unterminated armor block")
		}
		dec, err := base64.StdEncoding.DecodeString(b64.String())
		if err != nil {
			return nil, fmt.Errorf("armor: %w", err)
		}
		out = append(out, dec...)
	}
	return out, nil
}
