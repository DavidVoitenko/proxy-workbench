// SPDX-License-Identifier: MIT
// Convert a single verified HTML document on stdin. Only the digest leaves the worker.
package main

import (
	"bytes"
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"strings"
	"unicode/utf8"

	md "github.com/firecrawl/html-to-markdown"
	"github.com/firecrawl/html-to-markdown/plugin"
)

func main() {
	const limit = 256 * 1024
	body, err := io.ReadAll(io.LimitReader(os.Stdin, limit+1))
	if err != nil || len(body) == 0 || len(body) > limit || !utf8.Valid(body) {
		os.Exit(1)
	}

	// Match the converter and plugins in Firecrawl v2.10 apps/api/sharedLibs/go-html-to-md.
	converter := md.NewConverter("", true, nil)
	converter.Use(plugin.GitHubFlavored())
	converter.Use(plugin.RobustCodeBlock())
	markdown, err := converter.ConvertString(string(bytes.TrimPrefix(body, []byte("\xef\xbb\xbf"))))
	if err != nil || strings.TrimSpace(markdown) == "" {
		os.Exit(1)
	}
	fmt.Printf("%x\n", sha256.Sum256([]byte(markdown)))
}
