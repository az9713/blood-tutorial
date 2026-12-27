// Command ledger keeps expenses in one JSON file. See SPEC.md.
package main

import (
	"bufio"
	"cmp"
	"errors"
	"fmt"
	"os"
	"slices"
	"strconv"
)

const (
	maxCents  = 1_000_000_000_000_000_000
	maxID     = 9_007_199_254_740_991
	maxPeople = 1000
	maxSum    = 9_223_372_036_854_775_807
)

// Exit statuses.
const (
	exitUsage   = 2 // bad arguments, or a rule that needs the file is broken
	exitInvalid = 3 // the file is not valid
	exitOS      = 4 // the operating system refused
)

type exitError struct {
	status int
	msg    string
}

func (e *exitError) Error() string { return e.msg }

func fail(status int, format string, args ...any) error {
	return &exitError{status, fmt.Sprintf(format, args...)}
}

func main() {
	out := bufio.NewWriterSize(os.Stdout, 64<<10)
	err := run(os.Args[1:], out)
	if err == nil {
		if werr := out.Flush(); werr != nil {
			err = fail(exitOS, "cannot write the output: %v", werr)
		}
	}
	if err != nil {
		fmt.Fprintf(os.Stderr, "error: %v\n", err)
		status := exitOS
		if e, ok := errors.AsType[*exitError](err); ok {
			status = e.status
		}
		os.Exit(status)
	}
}

// run executes one command. It writes to out only when the command succeeds.
func run(args []string, out *bufio.Writer) error {
	if len(args) == 0 {
		return fail(exitUsage, "no command; use add, remove, list, total, report or split")
	}
	name, args := args[0], args[1:]
	switch name {
	case "add":
		return cmdAdd(args, out)
	case "remove":
		return cmdRemove(args, out)
	case "list":
		return cmdList(args, out)
	case "total":
		return cmdTotal(args, out)
	case "report":
		return cmdReport(args, out)
	case "split":
		return cmdSplit(args, out)
	}
	return fail(exitUsage, "unknown command %q", name)
}

func ledgerPath() string {
	if p, ok := os.LookupEnv("LEDGER_FILE"); ok {
		return p
	}
	return "ledger.json"
}

func wantArgs(args []string, n int, usage string) error {
	if len(args) != n {
		return fail(exitUsage, "wrong number of arguments; usage: ledger %s", usage)
	}
	return nil
}

func numberArg(name, s string, limit int64) (int64, error) {
	n, ok := parseNumber(s, limit)
	if !ok {
		return 0, fail(exitUsage, "%s must be a whole number from 1 to %d, not %q", name, limit, s)
	}
	return n, nil
}

func tagArg(s string) error {
	if !validTag(s) {
		return fail(exitUsage, "TAG must be 1 to 32 characters from a-z, 0-9 and -, not %q", s)
	}
	return nil
}

func cmdAdd(args []string, out *bufio.Writer) error {
	if err := wantArgs(args, 2, "add CENTS TAG"); err != nil {
		return err
	}
	cents, err := numberArg("CENTS", args[0], maxCents)
	if err != nil {
		return err
	}
	tag := args[1]
	if err := tagArg(tag); err != nil {
		return err
	}
	var id int64
	err = update(ledgerPath(), func(l *ledger) error {
		if l.nextID >= maxID {
			return fail(exitUsage, "no ids are left")
		}
		if cents > maxSum-l.sum {
			return fail(exitUsage, "the sum of all entries would be larger than %d", int64(maxSum))
		}
		id = l.nextID
		l.entries = append(l.entries, entry{id, cents, tag})
		l.sum += cents
		l.nextID++
		return nil
	})
	if err != nil {
		return err
	}
	fmt.Fprintf(out, "added %d\n", id)
	return nil
}

func cmdRemove(args []string, out *bufio.Writer) error {
	if err := wantArgs(args, 1, "remove ID"); err != nil {
		return err
	}
	id, err := numberArg("ID", args[0], maxID)
	if err != nil {
		return err
	}
	err = update(ledgerPath(), func(l *ledger) error {
		i, found := slices.BinarySearchFunc(l.entries, id, func(e entry, id int64) int {
			return cmp.Compare(e.id, id)
		})
		if !found {
			return fail(exitUsage, "there is no entry with id %d", id)
		}
		l.sum -= l.entries[i].cents
		l.entries = slices.Delete(l.entries, i, i+1)
		return nil
	})
	if err != nil {
		return err
	}
	fmt.Fprintf(out, "removed %d\n", id)
	return nil
}

func cmdList(args []string, out *bufio.Writer) error {
	if err := wantArgs(args, 0, "list"); err != nil {
		return err
	}
	l, err := load(ledgerPath())
	if err != nil {
		return err
	}
	var line []byte
	for _, e := range l.entries {
		line = strconv.AppendInt(line[:0], e.id, 10)
		line = append(line, ' ')
		line = strconv.AppendInt(line, e.cents, 10)
		line = append(line, ' ')
		line = append(line, e.tag...)
		line = append(line, '\n')
		out.Write(line) // an error stays in out until Flush
	}
	return nil
}

func cmdTotal(args []string, out *bufio.Writer) error {
	if len(args) > 1 {
		return wantArgs(args, 1, "total [TAG]")
	}
	if len(args) == 1 {
		if err := tagArg(args[0]); err != nil {
			return err
		}
	}
	l, err := load(ledgerPath())
	if err != nil {
		return err
	}
	sum := l.sum
	if len(args) == 1 {
		sum = 0
		for _, e := range l.entries {
			if e.tag == args[0] {
				sum += e.cents
			}
		}
	}
	fmt.Fprintln(out, sum)
	return nil
}

func cmdReport(args []string, out *bufio.Writer) error {
	if err := wantArgs(args, 0, "report"); err != nil {
		return err
	}
	l, err := load(ledgerPath())
	if err != nil {
		return err
	}
	type row struct {
		tag        string
		sum, count int64
	}
	var rows []row
	index := map[string]int{}
	for _, e := range l.entries {
		i, ok := index[e.tag]
		if !ok {
			i = len(rows)
			index[e.tag] = i
			rows = append(rows, row{tag: e.tag})
		}
		rows[i].sum += e.cents
		rows[i].count++
	}
	slices.SortFunc(rows, func(a, b row) int {
		return cmp.Or(cmp.Compare(b.sum, a.sum), cmp.Compare(a.tag, b.tag))
	})
	for _, r := range rows {
		fmt.Fprintln(out, r.tag, r.sum, r.count)
	}
	return nil
}

func cmdSplit(args []string, out *bufio.Writer) error {
	if err := wantArgs(args, 2, "split CENTS PEOPLE"); err != nil {
		return err
	}
	cents, err := numberArg("CENTS", args[0], maxCents)
	if err != nil {
		return err
	}
	people, err := numberArg("PEOPLE", args[1], maxPeople)
	if err != nil {
		return err
	}
	share, extra := cents/people, cents%people
	for i := range people {
		if i > 0 {
			out.WriteByte(' ')
		}
		s := share
		if i < extra {
			s++
		}
		out.WriteString(strconv.FormatInt(s, 10))
	}
	out.WriteByte('\n')
	return nil
}
