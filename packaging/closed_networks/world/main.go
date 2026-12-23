// The open side of the laboratory: DNS, encrypted DNS, web sites, the hosts of the lists and of the core. One process
// answers for every address and every name, with certificates of an authority that only the laboratory knows.
package main

import (
	"bufio"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/base64"
	"encoding/binary"
	"encoding/json"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"log"
	"math/big"
	"net"
	"net/http"
	"net/netip"
	"os"
	"strings"
	"sync"
	"time"
)

func must[T any](value T, err error) T {
	if err != nil {
		log.Fatal(err)
	}
	return value
}

type authority struct {
	sync.Mutex
	certificate *x509.Certificate
	key         any
	issued      map[string]*tls.Certificate
}

func load(certificate, key string) *authority {
	block, _ := pem.Decode(must(os.ReadFile(certificate)))
	secret, _ := pem.Decode(must(os.ReadFile(key)))
	return &authority{certificate: must(x509.ParseCertificate(block.Bytes)),
		key: must(x509.ParsePKCS8PrivateKey(secret.Bytes)), issued: map[string]*tls.Certificate{}}
}

func (a *authority) issue(name string, address net.IP) (*tls.Certificate, error) {
	a.Lock()
	defer a.Unlock()
	at := name + "|" + address.String()
	if found := a.issued[at]; found != nil {
		return found, nil
	}
	key, err := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	if err != nil {
		return nil, err
	}
	leaf := &x509.Certificate{SerialNumber: big.NewInt(time.Now().UnixNano()), Subject: pkix.Name{CommonName: name},
		NotBefore: time.Now().Add(-24 * time.Hour), NotAfter: time.Now().Add(60 * 24 * time.Hour),
		KeyUsage: x509.KeyUsageDigitalSignature, ExtKeyUsage: []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth}}
	if name != "" {
		leaf.DNSNames = []string{name}
	}
	if address != nil {
		leaf.IPAddresses = []net.IP{address}
	}
	raw, err := x509.CreateCertificate(rand.Reader, leaf, a.certificate, &key.PublicKey, a.key)
	if err != nil {
		return nil, err
	}
	made := &tls.Certificate{Certificate: [][]byte{raw, a.certificate.Raw}, PrivateKey: key}
	a.issued[at] = made
	return made, nil
}

type world struct {
	names map[string][]string // name or *.name -> addresses
	files map[string]string   // host/path -> file, or "-> url" for a redirect
	log   chan []byte
}

func (w *world) lookup(name string) ([]string, bool) {
	name = strings.TrimSuffix(strings.ToLower(name), ".")
	if found, ok := w.names[name]; ok {
		return found, true
	}
	for {
		_, rest, ok := strings.Cut(name, ".")
		if !ok {
			return nil, false
		}
		if found, ok := w.names["*."+rest]; ok {
			return found, true
		}
		name = rest
	}
}

// answer builds the reply to one question. Only A has addresses: there is no IPv6 in the laboratory.
func (w *world) answer(query []byte) []byte {
	if len(query) < 17 {
		return nil
	}
	at, labels := 12, []string{}
	for at < len(query) && query[at] != 0 {
		n := int(query[at])
		if n > 63 || at+1+n >= len(query) {
			return nil
		}
		labels = append(labels, string(query[at+1:at+1+n]))
		at += 1 + n
	}
	if at+5 > len(query) {
		return nil
	}
	kind := binary.BigEndian.Uint16(query[at+1:])
	out := append([]byte(nil), query[:at+5]...)
	out[2], out[3] = 0x81, 0x80
	clear(out[6:12])
	found, known := w.lookup(strings.Join(labels, "."))
	if !known {
		out[3] |= 3
	} else if kind == 1 {
		binary.BigEndian.PutUint16(out[6:], uint16(len(found)))
		for _, item := range found {
			address := netip.MustParseAddr(item).As4()
			out = append(append(out, 0xc0, 12, 0, 1, 0, 1, 0, 0, 0, 60, 0, 4), address[:]...)
		}
	}
	return out
}

func (w *world) stream(connection net.Conn) {
	defer connection.Close()
	for {
		_ = connection.SetDeadline(time.Now().Add(10 * time.Second))
		var size [2]byte
		if _, err := io.ReadFull(connection, size[:]); err != nil {
			return
		}
		query := make([]byte, binary.BigEndian.Uint16(size[:]))
		if _, err := io.ReadFull(connection, query); err != nil {
			return
		}
		reply := w.answer(query)
		if reply == nil {
			return
		}
		_, _ = connection.Write(append([]byte{byte(len(reply) >> 8), byte(len(reply))}, reply...))
	}
}

func (w *world) note(kind string, r *http.Request) {
	from, _, _ := net.SplitHostPort(r.RemoteAddr)
	to := ""
	if at, ok := r.Context().Value(http.LocalAddrContextKey).(net.Addr); ok {
		to, _, _ = net.SplitHostPort(at.String())
	}
	line, _ := json.Marshal(map[string]any{"t": float64(time.Now().UnixMilli()) / 1000, "kind": kind, "from": from, "to": to,
		"host": r.Host, "path": r.URL.Path})
	select {
	case w.log <- append(line, '\n'):
	default:
	}
}

var filler = strings.Repeat("<p>An ordinary page with enough words to be longer than a short one.</p>\n", 900)

func (w *world) ServeHTTP(out http.ResponseWriter, r *http.Request) {
	w.note("http", r)
	host, _, err := net.SplitHostPort(r.Host)
	if err != nil {
		host = r.Host
	}
	host = strings.ToLower(host)
	from, _, _ := net.SplitHostPort(r.RemoteAddr)
	switch {
	case r.URL.Path == "/cdn-cgi/trace":
		fmt.Fprintf(out, "h=%s\nip=%s\nloc=DE\ntls=TLSv1.3\nwarp=off\n", host, from)
		return
	case r.URL.Path == "/dns-query":
		query, err := base64.RawURLEncoding.DecodeString(r.URL.Query().Get("dns"))
		if r.Method == http.MethodPost {
			query, err = io.ReadAll(io.LimitReader(r.Body, 4096))
		}
		reply := w.answer(query)
		if err != nil || reply == nil {
			http.Error(out, "", http.StatusBadRequest)
			return
		}
		out.Header().Set("Content-Type", "application/dns-message")
		_, _ = out.Write(reply)
		return
	case strings.HasSuffix(host, "ipify.org") || host == "ifconfig.me" || host == "icanhazip.com" || host == "checkip.amazonaws.com":
		if r.URL.Query().Get("format") == "json" {
			fmt.Fprintf(out, `{"ip":"%s"}`, from)
		} else {
			fmt.Fprintln(out, from)
		}
		return
	case strings.HasSuffix(r.URL.Path, "generate_204"):
		out.WriteHeader(http.StatusNoContent)
		return
	case r.URL.Path == "/long": // Twelve seconds of one connection, as a film or a call has it.
		out.Header().Set("Content-Length", fmt.Sprint(100*4096))
		for range 100 {
			if _, err := out.Write([]byte(strings.Repeat("0123456789abcdef", 256))); err != nil {
				return
			}
			out.(http.Flusher).Flush()
			time.Sleep(120 * time.Millisecond)
		}
		return
	case r.URL.Path == "/big":
		out.Header().Set("Content-Type", "application/octet-stream")
		out.Header().Set("Content-Length", fmt.Sprint(1<<20))
		_, _ = out.Write([]byte(strings.Repeat("0123456789abcdef", 1<<16)))
		return
	}
	for _, at := range []string{host + r.URL.Path, host + "/*"} {
		target, found := w.files[at]
		if !found {
			continue
		}
		if to, redirect := strings.CutPrefix(target, "-> "); redirect {
			http.Redirect(out, r, to, http.StatusFound)
			return
		}
		out.Header().Set("Content-Type", "text/plain; charset=utf-8")
		file, err := os.Open(target)
		if err != nil {
			http.NotFound(out, r)
			return
		}
		defer file.Close()
		http.ServeContent(out, r, "", time.Time{}, file)
		return
	}
	title := host
	if host == "example.com" {
		title = "Example Domain"
	}
	out.Header().Set("Content-Type", "text/html; charset=utf-8")
	fmt.Fprintf(out, "<!doctype html><html><head><title>%s</title></head><body><h1>%s</h1>\n%s</body></html>", title, title, filler)
}

func main() {
	directory := flag.String("dir", ".", "folder with ca.crt, ca.key, names.json and files.json")
	logged := flag.String("log", "requests.jsonl", "file for one JSON line per request")
	flag.Parse()
	w := &world{log: make(chan []byte, 1<<16)}
	log.SetOutput(io.Discard)
	for name, target := range map[string]any{"names": &w.names, "files": &w.files} {
		if err := json.Unmarshal(must(os.ReadFile(*directory+"/"+name+".json")), target); err != nil {
			fmt.Fprintln(os.Stderr, name, err)
			os.Exit(1)
		}
	}
	file := must(os.Create(*logged))
	go func() {
		out := bufio.NewWriter(file)
		for {
			select {
			case line := <-w.log:
				_, _ = out.Write(line)
			case <-time.After(200 * time.Millisecond):
				_ = out.Flush()
			}
		}
	}()
	signer := load(*directory+"/ca.crt", *directory+"/ca.key")
	settings := &tls.Config{MinVersion: tls.VersionTLS12, NextProtos: []string{"h2", "http/1.1"},
		GetCertificate: func(hello *tls.ClientHelloInfo) (*tls.Certificate, error) {
			return signer.issue(strings.ToLower(hello.ServerName), hello.Conn.LocalAddr().(*net.TCPAddr).IP)
		}}
	datagrams := must(net.ListenPacket("udp4", "0.0.0.0:53")).(*net.UDPConn)
	go w.datagrams(datagrams)
	for port, encrypted := range map[int]bool{53: false, 853: true} {
		listener := must(net.Listen("tcp4", fmt.Sprintf("0.0.0.0:%d", port)))
		if encrypted {
			dot := settings.Clone()
			dot.NextProtos = nil
			listener = tls.NewListener(listener, dot)
		}
		go func() {
			for {
				connection, err := listener.Accept()
				if err != nil {
					return
				}
				go w.stream(connection)
			}
		}()
	}
	plain := &http.Server{Addr: "0.0.0.0:80", Handler: w}
	go func() { _ = plain.ListenAndServe() }()
	secure := &http.Server{Handler: w, TLSConfig: settings, ErrorLog: log.New(io.Discard, "", 0)}
	listener := must(net.Listen("tcp4", "0.0.0.0:443"))
	fmt.Println("ready")
	_ = secure.ServeTLS(listener, "", "")
}
