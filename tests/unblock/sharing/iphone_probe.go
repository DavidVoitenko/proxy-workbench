// Local HTTPS 204 origin and bidirectional TCP meter for iphone_traffic.py.
package main

import (
	"encoding/pem"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"time"
)

func relay(client net.Conn, peer string) {
	defer client.Close()
	server, err := net.DialTimeout("tcp4", peer, 3*time.Second)
	if err != nil {
		return
	}
	defer server.Close()
	end := time.Now().Add(5 * time.Second)
	client.SetDeadline(end)
	server.SetDeadline(end)
	up := make(chan int64, 1)
	go func() {
		n, _ := io.Copy(server, io.LimitReader(client, 65536))
		server.(*net.TCPConn).CloseWrite()
		up <- n
	}()
	down, _ := io.Copy(client, io.LimitReader(server, 65536))
	client.(*net.TCPConn).CloseWrite()
	fmt.Println(<-up, down)
}

func main() {
	origin := httptest.NewTLSServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusNoContent)
	}))
	defer origin.Close()
	meter, err := net.Listen("tcp4", "127.0.0.1:0")
	if err != nil {
		panic(err)
	}
	defer meter.Close()
	fmt.Println(origin.URL, meter.Addr().(*net.TCPAddr).Port)
	pem.Encode(os.Stdout, &pem.Block{Type: "CERTIFICATE", Bytes: origin.Certificate().Raw})
	peer := "127.0.0.1:" + os.Args[1]
	for {
		client, err := meter.Accept()
		if err != nil {
			return
		}
		go relay(client, peer)
	}
}
