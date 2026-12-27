package main

import (
	"errors"
	"fmt"
	"hash/fnv"
	"io"
	"io/fs"
	"os"
	"strings"
	"syscall"
)

// The ledger file is only ever replaced with rename, so a reader always sees a
// complete version and needs no lock. Writers hold an flock on the folder of
// the file. The kernel drops that lock when a process dies, and it needs no
// extra file.

// load reads and validates the ledger at path.
func load(path string) (*ledger, error) {
	// O_NONBLOCK: do not hang if the path is a named pipe.
	f, err := os.OpenFile(path, os.O_RDONLY|syscall.O_NONBLOCK, 0)
	if errors.Is(err, fs.ErrNotExist) {
		if err := checkMissing(path); err != nil {
			return nil, fail(exitOS, "cannot read the ledger: %v", err)
		}
		return &ledger{nextID: 1}, nil
	}
	if err != nil {
		return nil, fail(exitOS, "cannot read the ledger: %v", err)
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil {
		return nil, fail(exitOS, "cannot read the ledger: %v", err)
	}
	if info.IsDir() {
		return nil, fail(exitOS, "cannot read the ledger: %s is a folder", path)
	}
	if !info.Mode().IsRegular() {
		return nil, fail(exitInvalid, "%s is not a regular file", path)
	}
	data := make([]byte, 0, info.Size()+1)
	for {
		n, err := f.Read(data[len(data):cap(data)])
		data = data[:len(data)+n]
		if err == io.EOF {
			break
		}
		if err != nil {
			return nil, fail(exitOS, "cannot read the ledger: %v", err)
		}
		if len(data) == cap(data) {
			data = append(data, 0)[:len(data)]
		}
	}
	l, err := decode(data)
	if err != nil {
		return nil, fail(exitInvalid, "%s is not a valid ledger: %v", path, err)
	}
	return l, nil
}

// checkMissing tells if a file that does not exist could be created: its
// folder must exist and the path must name a file.
func checkMissing(path string) error {
	dir, base := splitPath(resolve(path))
	if base == "" {
		return fmt.Errorf("%q is not a file name", path)
	}
	info, err := os.Stat(dir)
	if err != nil {
		return err
	}
	if !info.IsDir() {
		return fmt.Errorf("%s is not a folder", dir)
	}
	return nil
}

// splitPath does not clean the path, because "a/.." is not always "." when
// there are symbolic links. dir+base always names the same file as path.
func splitPath(path string) (dir, base string) {
	i := strings.LastIndexByte(path, '/')
	if i < 0 {
		return "./", path
	}
	return path[:i+1], path[i+1:]
}

// resolve follows path while it is a symbolic link, so that an update replaces
// the file and not the link. The last target does not need to exist.
func resolve(path string) string {
	for range 40 { // the limit of Linux
		target, err := os.Readlink(path)
		if err != nil {
			break
		}
		if !strings.HasPrefix(target, "/") {
			dir, _ := splitPath(path)
			target = dir + target
		}
		path = target
	}
	return path
}

// update changes the ledger at path. Nothing is written if change fails.
func update(path string, change func(*ledger) error) error {
	path = resolve(path)
	dir, _ := splitPath(path)
	// Without the lock nothing is written, but the errors of the file itself
	// come first.
	lockErr := lockDir(dir)
	l, err := load(path)
	if err != nil {
		return err
	}
	if err := change(l); err != nil {
		return err
	}
	if lockErr != nil {
		return fail(exitOS, "cannot lock the folder of the ledger: %v", lockErr)
	}
	if err := replace(path, encode(l)); err != nil {
		return fail(exitOS, "cannot write the ledger: %v", err)
	}
	return nil
}

// lockDir waits for the lock and holds it until the process ends.
func lockDir(dir string) error {
	// A plain descriptor: the garbage collector must not close it.
	fd, err := retry(func() (int, error) {
		return syscall.Open(dir, syscall.O_RDONLY|syscall.O_DIRECTORY|syscall.O_CLOEXEC, 0)
	})
	if err != nil {
		return &fs.PathError{Op: "open", Path: dir, Err: err}
	}
	_, err = retry(func() (int, error) { return 0, syscall.Flock(fd, syscall.LOCK_EX) })
	if err != nil {
		return &fs.PathError{Op: "flock", Path: dir, Err: err}
	}
	return nil
}

func retry(call func() (int, error)) (int, error) {
	for {
		n, err := call()
		if err != syscall.EINTR {
			return n, err
		}
	}
}

// replace puts data in the file at path in one step. The lock must be held.
func replace(path string, data []byte) (err error) {
	// rename ignores the permissions of the old file, so check them here.
	var old fs.FileInfo
	f, err := os.OpenFile(path, os.O_WRONLY, 0)
	if err == nil {
		old, err = f.Stat()
		f.Close()
	}
	if err != nil && !errors.Is(err, fs.ErrNotExist) {
		return err
	}

	tmp, err := createTemp(path, old == nil)
	if err != nil {
		return err
	}
	defer func() {
		if err != nil {
			tmp.Close()
			os.Remove(tmp.Name())
		}
	}()
	if old != nil {
		if st, ok := old.Sys().(*syscall.Stat_t); ok {
			// Only root can always do this; it is no reason to stop.
			_ = tmp.Chown(int(st.Uid), int(st.Gid))
		}
		if err = tmp.Chmod(old.Mode()); err != nil {
			return err
		}
	}
	if _, err = tmp.Write(data); err != nil {
		return err
	}
	if err = tmp.Sync(); err != nil {
		return err
	}
	if err = tmp.Close(); err != nil {
		return err
	}
	return os.Rename(tmp.Name(), path)
}

// createTemp creates the temporary file beside path. The name depends only on
// path, so a file that stays after a killed process is removed by the next
// update and such files do not add up. If something else blocks the name, the
// next name is used.
func createTemp(path string, isNew bool) (f *os.File, err error) {
	perm := fs.FileMode(0o600) // replace sets the final mode
	if isNew {
		perm = 0o666
	}
	dir, base := splitPath(path)
	h := fnv.New64a()
	h.Write([]byte(base))
	for i := range 100 {
		// The hash keeps the name short if base is as long as allowed.
		name := fmt.Sprintf("%s.ledger-%016x-%d.tmp", dir, h.Sum64(), i)
		os.Remove(name)
		f, err = os.OpenFile(name, os.O_WRONLY|os.O_CREATE|os.O_EXCL, perm)
		if !errors.Is(err, fs.ErrExist) {
			break
		}
	}
	return f, err
}
