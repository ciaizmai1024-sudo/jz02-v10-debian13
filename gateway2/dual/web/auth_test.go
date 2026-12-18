package main
import("strings";"testing")
func TestAuth(t*testing.T){if !authorized("pw1234567","pw1234567"){t.Fatal("match")}
 if authorized("x",""){t.Fatal("empty want")}
 if authorized(strings.Repeat("a",65),strings.Repeat("a",65)){t.Fatal("long want")}
 if authorized("a","b"){t.Fatal("mismatch")}}
func TestPskOf(t*testing.T){raw:="[wifi-security]\nkey-mgmt=wpa-psk\npsk=pw1234567\n[wifi]\nssid=x\n"
 if pskOf(raw)!="pw1234567"{t.Fatal("plain")}
 if pskOf("[wifi-security]\npsk=a\\sb\\\\c\n")!="a b\\c"{t.Fatal("unescape")}
 if pskOf("[wifi]\nssid=a\n")!=""{t.Fatal("no psk")}}
