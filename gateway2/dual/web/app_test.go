package main
import "testing"
const ini="[connection]\nid=JZ02-V10\nuuid="+uuid+"\ntype=wifi\n[wifi]\nssid=12345\nmode=ap\n[wifi-security]\nkey-mgmt=wpa-psk\npsk=old\n[bridge-port]\ncontroller=d7475873-e6b4-4dd6-ae25-60e7a283e947\nport-type=bridge\n"
func TestUpdate(t *testing.T){
 v,ok:=update(ini,Change{SSID:"新热点",Password:`p"a\ b`});
 if(!ok){t.Fatal("not ok")}
 want:="[connection]\nid=JZ02-V10\nuuid="+uuid+"\ntype=wifi\n[wifi]\nssid=新热点\nmode=ap\n[wifi-security]\nkey-mgmt=wpa-psk\npsk=p\"a\\\\\\sb\n[bridge-port]\ncontroller=d7475873-e6b4-4dd6-ae25-60e7a283e947\nport-type=bridge\n"
 if(v!=want){t.Fatalf("got  %q\nwant %q",v,want)}
 if _,ok:=update("garbage",Change{SSID:"x"});ok{t.Fatal("bad ini accepted")}
 if v,_:=update(ini,Change{SSID:"12345"});v!=ini{t.Fatalf("unchanged mismatch: %q",v)}
}
func TestTx(t *testing.T){
 if _,ok:=parseTx("Interface wlan0\n\tmode AP\n\ttxpower 5.00 dBm\n");!ok{t.Fatal("parse")}
 if _,ok:=parseTx("Interface wlan0\n");ok{t.Fatal("missing parsed")}
 for _,p:=range []string{"auto","0","300","500","800","1000","1500","2000"}{if !validTx(Change{Power:p,Token:"x"}){t.Fatalf("%s rejected",p)}}
 for _,p:=range []string{"700","","autoo","100","2500"}{if validTx(Change{Power:p,Token:"x"}){t.Fatalf("%s accepted",p)}}
 if got:=tail("a\nb\nc\n",2);got!="b\nc"{t.Fatalf("tail %q",got)}
}
func TestClients(t *testing.T){
 cs:=clients("Station aa:bb:cc:dd:ee:ff (on wlan0)\n","  aa:bb:cc:dd:ee:ff dev wlan0 master br0\n  02:00:00:00:00:02 dev usb0 master br0\n","100.64.66.5 lladdr aa:bb:cc:dd:ee:ff REACHABLE\ndead be ef lladdr aa:aa:aa:aa:aa:aa REACHABLE\n","1893451200 02:00:00:00:00:02 100.64.66.6 ubuntu",1893451000)
 if len(cs)!=2{t.Fatalf("%+v",cs)}
 got:=map[string]*Client{};for _,c:=range cs{got[c.MAC]=c}
 c:=got["aa:bb:cc:dd:ee:ff"]
 if c.Port!="Wi-Fi"||len(c.IP)!=1||c.IP[0]!="100.64.66.5"{t.Fatalf("%+v",c)}
 c=got["02:00:00:00:00:02"]
 if c.Port!="USB"||len(c.IP)!=1||c.IP[0]!="100.64.66.6 (DHCP)"{t.Fatalf("%+v",c)}
}
