package main

import (
	"bytes"
	"fmt"
	"math/rand/v2"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"sync"
	"syscall"
	"testing"
	"time"
)

// The tests run the real program: this test binary starts itself as ledger.
func TestMain(m *testing.M) {
	if os.Getenv("LEDGER_TEST_MAIN") == "1" {
		main()
		os.Exit(0)
	}
	os.Exit(m.Run())
}

func command(file string, args ...string) *exec.Cmd {
	c := exec.Command(os.Args[0], args...)
	c.Env = append(os.Environ(), "LEDGER_TEST_MAIN=1", "LEDGER_FILE="+file)
	return c
}

func ledgerRun(t *testing.T, file string, args ...string) (string, int) {
	t.Helper()
	var out, errb bytes.Buffer
	c := command(file, args...)
	c.Stdout, c.Stderr = &out, &errb
	c.Run()
	code := c.ProcessState.ExitCode()
	if code == 0 && errb.Len() > 0 {
		t.Errorf("%q: stderr %q", args, &errb)
	}
	if code != 0 && (out.Len() > 0 || !strings.HasPrefix(errb.String(), "error: ")) {
		t.Errorf("%q: status %d, stdout %q, stderr %q", args, code, &out, &errb)
	}
	return out.String(), code
}

func want(t *testing.T, file, out string, code int, args ...string) {
	t.Helper()
	before, berr := os.ReadFile(file)
	o, c := ledgerRun(t, file, args...)
	if o != out || c != code {
		t.Errorf("%.80q: got %q status %d, want %q status %d", args, o, c, out, code)
	}
	if code != 0 {
		after, aerr := os.ReadFile(file)
		if !bytes.Equal(before, after) || (berr == nil) != (aerr == nil) {
			t.Errorf("%.80q: an error changed the file", args)
		}
	}
}

func write(t *testing.T, file, s string) {
	t.Helper()
	if err := os.WriteFile(file, []byte(s), 0o644); err != nil {
		t.Fatal(err)
	}
}

func names(t *testing.T, dir string) string {
	t.Helper()
	es, err := os.ReadDir(dir)
	if err != nil {
		t.Fatal(err)
	}
	var s []string
	for _, e := range es {
		s = append(s, e.Name())
	}
	return strings.Join(s, " ")
}

func TestCommands(t *testing.T) {
	dir := t.TempDir()
	f := filepath.Join(dir, "l.json")
	want(t, f, "", 0, "list")
	want(t, f, "", 0, "report")
	want(t, f, "0\n", 0, "total")
	want(t, f, "", 2, "remove", "1")
	if n := names(t, dir); n != "" {
		t.Fatalf("read commands made files: %s", n)
	}
	want(t, f, "added 1\n", 0, "add", "300", "food")
	want(t, f, "added 2\n", 0, "add", "300", "bus")
	want(t, f, "added 3\n", 0, "add", "700", "a-1")
	want(t, f, "added 4\n", 0, "add", "400", "zoo")
	want(t, f, "added 5\n", 0, "add", "300", "zoo")
	want(t, f, "a-1 700 1\nzoo 700 2\nbus 300 1\nfood 300 1\n", 0, "report")
	want(t, f, "2000\n", 0, "total")
	want(t, f, "700\n", 0, "total", "zoo")
	want(t, f, "0\n", 0, "total", "none")
	want(t, f, "removed 5\n", 0, "remove", "5")
	want(t, f, "", 2, "remove", "5")
	want(t, f, "added 6\n", 0, "add", "1", "x")
	want(t, f, "removed 1\n", 0, "remove", "1")
	want(t, f, "2 300 bus\n3 700 a-1\n4 400 zoo\n6 1 x\n", 0, "list")
	if n := names(t, dir); n != "l.json" {
		t.Errorf("files: %s", n)
	}
}

func TestSplit(t *testing.T) {
	f := "/no/such/folder"
	want(t, f, "4 3 3\n", 0, "split", "10", "3")
	want(t, f, "1 1 0 0\n", 0, "split", "2", "4")
	want(t, f, "7\n", 0, "split", "7", "1")
	want(t, f, "1000000000000000000\n", 0, "split", "1000000000000000000", "1")
	want(t, f, strings.Repeat("1000000000000000 ", 999)+"1000000000000000\n", 0, "split", "1000000000000000000", "1000")
	for _, a := range [][]string{{"0", "1"}, {"1", "0"}, {"1", "1001"}, {"1", "01"}, {"1"}, {"1", "1", "1"}, {}} {
		want(t, f, "", 2, append([]string{"split"}, a...)...)
	}
}

func TestBadArguments(t *testing.T) {
	bad := [][]string{
		{}, {""}, {"help"}, {"--help"}, {"Add", "1", "x"}, {"add"}, {"add", "1"}, {"add", "1", "x", "y"},
		{"list", "x"}, {"report", "x"}, {"total", "a", "b"}, {"total", ""}, {"total", "A"},
		{"remove"}, {"remove", "1", "2"}, {"remove", "0"}, {"remove", "9007199254740992"},
		{"add", "1", ""}, {"add", "1", "Food"}, {"add", "1", "a b"}, {"add", "1", "é"}, {"add", "1", "a\n"},
		{"add", "1", strings.Repeat("a", 33)},
	}
	for _, n := range []string{"", "0", "01", "+1", "-1", "1.0", "1e3", " 1", "1 ", "0x1", "1_0", "١",
		"1000000000000000001", "18446744073709551617", "99999999999999999999999"} {
		bad = append(bad, []string{"add", n, "x"}, []string{"split", n, "2"}, []string{"remove", n})
	}
	dir := t.TempDir()
	invalid := filepath.Join(dir, "invalid")
	write(t, invalid, "x")
	for _, a := range bad {
		want(t, invalid, "", 2, a...) // before status 3
		want(t, dir, "", 2, a...)     // before status 4
	}
}

func TestValidation(t *testing.T) {
	f := filepath.Join(t.TempDir(), "l")
	e := func(s string) string { return `{"next_id": 9, "entries": [` + s + `]}` }
	valid := map[string]string{
		e(""): "",
		"\r\n\t {\"entries\" : [ ] , \"next_id\":1}\n ":                          "",
		e(`{"tag":"b","cents":2,"id":1},{"id":8,"cents":3,"tag":"-"}`):           "1 2 b\n8 3 -\n",
		`{"\u006eext_id":2,"entries":[{"id":1,"cents":5,"tag":"\u002D\u0061"}]}`: "1 5 -a\n",
		`{"next_id":9007199254740991,"entries":[]}`:                              "",
	}
	for s, out := range valid {
		write(t, f, s)
		want(t, f, out, 0, "list")
	}
	invalid := []string{
		"", " ", "null", "[]", "{}", "x", `{"next_id":1}`, `{"entries":[]}`,
		`{"next_id":1,"entries":[]`, `{"next_id":1,"entries":[]}}`, `{"next_id":1,"entries":[]} {}`,
		`{"next_id":1,"entries":[],}`, `{"next_id":1,"entries":[],"x":1}`, `{"next_id":1,"next_id":1,"entries":[]}`,
		`{"Next_id":1,"entries":[]}`, `{"next_id":1,"entries":null}`, `{"next_id":1,"entries":{}}`,
		`{"next_id":0,"entries":[]}`, `{"next_id":-1,"entries":[]}`, `{"next_id":"1","entries":[]}`,
		`{"next_id":01,"entries":[]}`, `{"next_id":1.5,"entries":[]}`, `{"next_id":null,"entries":[]}`,
		`{"next_id":9007199254740992,"entries":[]}`, "\ufeff" + `{"next_id":1,"entries":[]}`,
		`{"next_id":1,"entries":[]}` + "\x00", `{"next_id":1 "entries":[]}`, "{\"next_id\":1,\v\"entries\":[]}",
		e(`{"id":9,"cents":1,"tag":"a"}`), e(`{"id":0,"cents":1,"tag":"a"}`), e(`{"id":1,"cents":0,"tag":"a"}`),
		e(`{"id":1,"cents":1000000000000000001,"tag":"a"}`), e(`{"id":1,"cents":1,"tag":""}`),
		e(`{"id":1,"cents":1,"tag":"A"}`), e(`{"id":1,"cents":1,"tag":"` + strings.Repeat("a", 33) + `"}`),
		e(`{"id":1,"cents":1,"tag":"a\n"}`), e("{\"id\":1,\"cents\":1,\"tag\":\"a\n\"}"), e(`{"id":1,"cents":1,"tag":"\u00e9"}`),
		e(`{"id":1,"cents":1,"tag":"\u+061"}`), e(`{"id":1,"cents":1,"tag":7}`), e(`{"id":1,"cents":"1","tag":"a"}`),
		e(`{"id":1,"cents":1}`), e(`{"id":1,"cents":1,"tag":"a","x":1}`), e(`{"id":1,"id":1,"cents":1,"tag":"a"}`),
		e(`{"id":2,"cents":1,"tag":"a"},{"id":1,"cents":1,"tag":"a"}`), e(`{"id":2,"cents":1,"tag":"a"},{"id":2,"cents":1,"tag":"a"}`),
		e(`{"id":1,"cents":1,"tag":"a"},`), e(`,`), e(`1`), e(`{"id":1,"cents":1,"tag":"a"} {"id":2,"cents":1,"tag":"a"}`),
	}
	for _, s := range invalid {
		write(t, f, s)
		for _, a := range [][]string{{"list"}, {"total"}, {"report"}, {"total", "a"}, {"add", "1", "a"}, {"remove", "1"}} {
			if o, c := ledgerRun(t, f, a...); o != "" || c != 3 {
				t.Errorf("%q %v: status %d", s, a, c)
			}
		}
		if b, _ := os.ReadFile(f); string(b) != s {
			t.Errorf("%q changed", s)
		}
	}
}

func TestLimits(t *testing.T) {
	f := filepath.Join(t.TempDir(), "l")
	for i := 1; i <= 9; i++ {
		want(t, f, fmt.Sprintf("added %d\n", i), 0, "add", "1000000000000000000", "a")
	}
	want(t, f, "", 2, "add", "223372036854775808", "a")
	want(t, f, "added 10\n", 0, "add", "223372036854775807", "a")
	want(t, f, "", 2, "add", "1", "a")
	want(t, f, "9223372036854775807\n", 0, "total")
	want(t, f, "a 9223372036854775807 10\n", 0, "report")
	b, _ := os.ReadFile(f)
	write(t, f, strings.Replace(string(b), "223372036854775807,", "223372036854775808,", 1))
	want(t, f, "", 3, "total")

	write(t, f, `{"next_id":9007199254740990,"entries":[]}`)
	want(t, f, "added 9007199254740990\n", 0, "add", "1", "a")
	want(t, f, "", 2, "add", "1", "a")
	want(t, f, "removed 9007199254740990\n", 0, "remove", "9007199254740990")
	want(t, f, "", 2, "add", "1", "a")
}

func TestSystemErrors(t *testing.T) {
	dir := t.TempDir()
	reg := filepath.Join(dir, "reg")
	write(t, reg, `{"next_id":2,"entries":[{"id":1,"cents":1,"tag":"a"}]}`)
	loop := filepath.Join(dir, "loop")
	os.Symlink("loop", loop)
	dangling := filepath.Join(dir, "dangling")
	os.Symlink("nodir/x", dangling)
	for _, p := range []string{dir, dir + "/", dir + "/no/l", reg + "/l", dir + "/new/", "", loop, dangling,
		dir + "/" + strings.Repeat("x", 256)} {
		for _, a := range [][]string{{"list"}, {"total"}, {"report"}, {"add", "1", "a"}, {"remove", "1"}} {
			want(t, p, "", 4, a...)
		}
	}
	long := dir + "/" + strings.Repeat("x", 255)
	want(t, long, "added 1\n", 0, "add", "1", "a")

	if os.Getuid() == 0 {
		t.Log("root: no permission tests")
		return
	}
	os.Chmod(reg, 0o444)
	want(t, reg, "1\n", 0, "total")
	want(t, reg, "", 2, "remove", "7")
	want(t, reg, "", 4, "add", "1", "a")
	os.Chmod(reg, 0)
	want(t, reg, "", 4, "list")
	os.Chmod(reg, 0o640)
	os.Chmod(dir, 0o555)
	want(t, reg, "1 1 a\n", 0, "list")
	want(t, reg, "", 4, "add", "1", "a")
	want(t, reg, "", 2, "remove", "7")
	want(t, dir+"/new", "", 4, "add", "1", "a")
	os.Chmod(dir, 0o755)
	want(t, reg, "added 2\n", 0, "add", "1", "a")
	if i, _ := os.Stat(reg); i.Mode() != 0o640 {
		t.Errorf("mode %v", i.Mode())
	}
}

func TestSymlinkAndDefaultPath(t *testing.T) {
	dir := t.TempDir()
	os.Mkdir(dir+"/sub", 0o755)
	os.Symlink("sub/real", dir+"/link")
	want(t, dir+"/link", "added 1\n", 0, "add", "5", "a")
	want(t, dir+"/link", "added 2\n", 0, "add", "5", "a")
	want(t, dir+"/sub/real", "10\n", 0, "total")
	if i, _ := os.Lstat(dir + "/link"); i.Mode()&os.ModeSymlink == 0 {
		t.Error("the link was replaced")
	}
	c := exec.Command(os.Args[0], "add", "1", "a")
	c.Dir = dir
	c.Env = []string{"LEDGER_TEST_MAIN=1"}
	if out, err := c.CombinedOutput(); string(out) != "added 1\n" {
		t.Errorf("%s %v", out, err)
	}
	want(t, dir+"/ledger.json", "1\n", 0, "total")
}

func TestConcurrent(t *testing.T) {
	dir := t.TempDir()
	f := dir + "/l"
	const n = 300
	ids := make([]string, n)
	var wg sync.WaitGroup
	for i := range n {
		wg.Go(func() {
			o, c := ledgerRun(t, f, "add", "1", "a")
			if c != 0 {
				t.Errorf("status %d", c)
				return
			}
			ids[i] = strings.TrimSpace(strings.TrimPrefix(o, "added "))
			if i%3 == 0 {
				if _, c := ledgerRun(t, f, "remove", ids[i]); c != 0 {
					t.Errorf("remove: status %d", c)
				}
			}
			if _, c := ledgerRun(t, f, "list"); c != 0 {
				t.Errorf("list: status %d", c)
			}
		})
	}
	wg.Wait()
	seen := map[string]bool{}
	for _, id := range ids {
		if seen[id] {
			t.Errorf("id %s used twice", id)
		}
		seen[id] = true
	}
	want(t, f, "200\n", 0, "total")
	want(t, f, "added 301\n", 0, "add", "1", "a")
	if s := names(t, dir); s != "l" {
		t.Errorf("files: %s", s)
	}
}

func TestKill(t *testing.T) {
	dir := t.TempDir()
	f := dir + "/l"
	l := &ledger{nextID: 20001}
	for i := range int64(20000) {
		l.entries = append(l.entries, entry{i + 1, 1, "tag"})
	}
	write(t, f, string(encode(l)))
	stale := 0
	next := int64(20001)
	for range 300 {
		c := command(f, "add", "1", "a")
		if err := c.Start(); err != nil {
			t.Fatal(err)
		}
		time.Sleep(time.Duration(rand.IntN(16000)) * time.Microsecond)
		c.Process.Signal(syscall.SIGKILL)
		c.Wait()
		if names(t, dir) != "l" {
			stale++
		}
		l, err := load(f)
		if err != nil {
			t.Fatal(err)
		}
		if l.nextID != next && l.nextID != next+1 || int64(len(l.entries)) != l.nextID-1 {
			t.Fatalf("next_id %d after %d", l.nextID, next)
		}
		next = l.nextID
	}
	t.Logf("%d adds finished, %d times a temporary file stayed", next-20001, stale)
	want(t, f, fmt.Sprintf("added %d\n", next), 0, "add", "1", "a")
	if s := names(t, dir); s != "l" {
		t.Errorf("files: %s", s)
	}
}

func TestBlockedTempNameAndFullDisk(t *testing.T) {
	dir := t.TempDir()
	f := dir + "/l"
	tmp, err := createTemp(f, true)
	if err != nil {
		t.Fatal(err)
	}
	os.Remove(tmp.Name())
	os.MkdirAll(tmp.Name()+"/x", 0o755)
	want(t, f, "added 1\n", 0, "add", "1", "a")

	// A file size limit of 0 blocks stands in for a full disk.
	before, _ := os.ReadFile(f)
	c := command(f)
	c.Path = "/bin/sh"
	c.Args = []string{"sh", "-c", `ulimit -f 0; exec "$0" add 1 a`, os.Args[0]}
	out, _ := c.Output()
	after, _ := os.ReadFile(f)
	if c.ProcessState.ExitCode() != 4 || len(out) > 0 || !bytes.Equal(before, after) {
		t.Errorf("full disk: %v, stdout %q", c.ProcessState, out)
	}
	if n := len(strings.Fields(names(t, dir))); n != 2 {
		t.Errorf("files: %s", names(t, dir))
	}
}
