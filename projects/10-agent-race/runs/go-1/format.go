package main

import (
	"errors"
	"fmt"
	"strconv"
)

type entry struct {
	id, cents int64
	tag       string
}

type ledger struct {
	nextID  int64
	entries []entry // ids go up strictly
	sum     int64   // sum of all cents
}

// parseNumber accepts decimal digits only, without a leading zero, from 1 to
// limit.
func parseNumber(s string, limit int64) (int64, bool) {
	// 19 digits always fit in a uint64.
	if len(s) == 0 || len(s) > 19 || s[0] == '0' {
		return 0, false
	}
	var n uint64
	for i := range len(s) {
		c := s[i]
		if c < '0' || c > '9' {
			return 0, false
		}
		n = n*10 + uint64(c-'0')
	}
	return int64(n), n <= uint64(limit)
}

func validTag(s string) bool {
	if len(s) < 1 || len(s) > 32 {
		return false
	}
	for i := range len(s) {
		c := s[i]
		if !(c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '-') {
			return false
		}
	}
	return true
}

// encode returns the file content for l.
func encode(l *ledger) []byte {
	b := make([]byte, 0, 64+64*len(l.entries))
	b = append(b, `{"next_id": `...)
	b = strconv.AppendInt(b, l.nextID, 10)
	b = append(b, `, "entries": [`...)
	for i, e := range l.entries {
		if i > 0 {
			b = append(b, ", "...)
		}
		b = append(b, `{"id": `...)
		b = strconv.AppendInt(b, e.id, 10)
		b = append(b, `, "cents": `...)
		b = strconv.AppendInt(b, e.cents, 10)
		b = append(b, `, "tag": "`...)
		b = append(b, e.tag...) // a valid tag needs no escapes
		b = append(b, `"}`...)
	}
	return append(b, "]}\n"...)
}

// decode reads and validates file content.
//
// encoding/json is too tolerant here: it ignores the case of keys and accepts
// duplicate keys and null. The shape is fixed, so a small strict parser does
// the work. All strings in a valid file are plain ASCII, thus any other string
// can be refused at once.
func decode(data []byte) (*ledger, error) {
	p := &parser{data: data, tags: map[string]string{}}
	l := &ledger{}
	err := p.object([]string{"next_id", "entries"}, func(key int) (err error) {
		if key == 0 {
			l.nextID, err = p.number("next_id", maxID)
			return err
		}
		return p.entries(l)
	})
	if err != nil {
		return nil, err
	}
	p.space()
	if p.pos != len(data) {
		return nil, p.errorf("there is text after the object")
	}
	if n := len(l.entries); n > 0 && l.entries[n-1].id >= l.nextID {
		return nil, errors.New("an id is not less than next_id")
	}
	return l, nil
}

type parser struct {
	data []byte
	pos  int
	tags map[string]string // one shared string for each tag
	buf  []byte
}

func (p *parser) errorf(format string, args ...any) error {
	return fmt.Errorf("at byte %d: %s", p.pos, fmt.Sprintf(format, args...))
}

func (p *parser) space() {
	for p.pos < len(p.data) {
		switch p.data[p.pos] {
		case ' ', '\t', '\n', '\r':
			p.pos++
		default:
			return
		}
	}
}

// take skips white space and then the byte c, if it is next.
func (p *parser) take(c byte) bool {
	p.space()
	if p.pos < len(p.data) && p.data[p.pos] == c {
		p.pos++
		return true
	}
	return false
}

func (p *parser) expect(c byte) error {
	if !p.take(c) {
		return p.errorf("expected '%c'", c)
	}
	return nil
}

// object reads an object that has each key of keys exactly once, in any order.
// It calls value with the index of the key when a value is next.
func (p *parser) object(keys []string, value func(key int) error) error {
	if err := p.expect('{'); err != nil {
		return err
	}
	var seen uint
	for n := range keys {
		if n > 0 {
			if err := p.expect(','); err != nil {
				return err
			}
		}
		name, err := p.str()
		if err != nil {
			return err
		}
		key := -1
		for i, k := range keys {
			if string(name) == k {
				key = i
			}
		}
		if key < 0 {
			return p.errorf("unknown key %q", name)
		}
		if seen&(1<<key) != 0 {
			return p.errorf("duplicate key %q", name)
		}
		seen |= 1 << key
		if err := p.expect(':'); err != nil {
			return err
		}
		if err := value(key); err != nil {
			return err
		}
	}
	return p.expect('}')
}

func (p *parser) entries(l *ledger) error {
	if err := p.expect('['); err != nil {
		return err
	}
	if p.take(']') {
		return nil
	}
	keys := []string{"id", "cents", "tag"}
	var e entry
	field := func(key int) (err error) {
		switch key {
		case 0:
			e.id, err = p.number("id", maxID)
		case 1:
			e.cents, err = p.number("cents", maxCents)
		default:
			e.tag, err = p.tag()
		}
		return err
	}
	var last int64
	for {
		if err := p.object(keys, field); err != nil {
			return err
		}
		if e.id <= last {
			return p.errorf("the ids do not go up")
		}
		last = e.id
		if e.cents > maxSum-l.sum {
			return p.errorf("the sum of all cents is too large")
		}
		l.sum += e.cents
		l.entries = append(l.entries, e)
		if !p.take(',') {
			return p.expect(']')
		}
	}
}

func (p *parser) number(name string, limit int64) (int64, error) {
	p.space()
	start := p.pos
	for p.pos < len(p.data) && p.data[p.pos] >= '0' && p.data[p.pos] <= '9' {
		p.pos++
	}
	n, ok := parseNumber(string(p.data[start:p.pos]), limit)
	if !ok {
		return 0, p.errorf("%s must be a whole number from 1 to %d", name, limit)
	}
	return n, nil
}

func (p *parser) tag() (string, error) {
	b, err := p.str()
	if err != nil {
		return "", err
	}
	if s, ok := p.tags[string(b)]; ok {
		return s, nil
	}
	s := string(b)
	if !validTag(s) {
		return "", p.errorf("the tag %q is not valid", s)
	}
	p.tags[s] = s
	return s, nil
}

// str reads a string. The result is valid until the next call. It refuses
// strings with characters that no key and no tag can have.
func (p *parser) str() ([]byte, error) {
	if err := p.expect('"'); err != nil {
		return nil, err
	}
	p.buf = p.buf[:0]
	for p.pos < len(p.data) {
		c := p.data[p.pos]
		p.pos++
		switch {
		case c == '"':
			return p.buf, nil
		case c == '\\':
			// Only \uXXXX can give a character that is allowed here.
			if p.pos+5 > len(p.data) || p.data[p.pos] != 'u' {
				return nil, p.errorf("the string is not a key or a tag")
			}
			n, err := strconv.ParseUint(string(p.data[p.pos+1:p.pos+5]), 16, 16)
			if err != nil || n < 0x20 || n > 0x7e {
				return nil, p.errorf("the string is not a key or a tag")
			}
			c = byte(n)
			p.pos += 5
		case c < 0x20 || c > 0x7e:
			return nil, p.errorf("the string is not a key or a tag")
		}
		p.buf = append(p.buf, c)
	}
	return nil, p.errorf("the string has no end")
}
