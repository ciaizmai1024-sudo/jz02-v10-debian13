package main
import("strings";"testing")
func TestAuth(t*testing.T){if !authorized("pw1234567","pw1234567"){t.Fatal("match")}
 if authorized("x",""){t.Fatal("empty want")}
 if authorized(strings.Repeat("a",65),strings.Repeat("a",65)){t.Fatal("long want")}
 if authorized("a","b"){t.Fatal("mismatch")}}
