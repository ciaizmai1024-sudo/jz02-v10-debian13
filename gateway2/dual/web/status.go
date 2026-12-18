package main
import("net";"os";"path/filepath";"sort";"strconv";"strings";"time")
type Client struct{MAC,Port,State string; IP []string}
func clients(stations,fdb,neighbors,leases string,now int64)[]*Client{
 rows:=map[string]*Client{}; list:=[]*Client{}
 add:=func(mac,port,state string){if _,e:=net.ParseMAC(mac);e!=nil||rows[mac]!=nil{return};c:=&Client{mac,port,state,[]string{}};rows[mac]=c;list=append(list,c)}
 for _,l:=range strings.Split(stations,"\n"){f:=strings.Fields(l);if len(f)>1&&f[0]=="Station"{add(f[1],"Wi-Fi","已关联")}}
 for _,l:=range strings.Split(fdb,"\n"){f:=strings.Fields(l);if len(f)>3&&f[2]=="usb0"&&strings.Contains(l,"master br0")&&!strings.Contains(l,"permanent"){add(f[0],"USB","近期活动")}}
 seen:=map[string]bool{};has4:=map[string]bool{}
 for _,l:=range strings.Split(neighbors,"\n"){f:=strings.Fields(l);if len(f)<4||f[1]!="lladdr"{continue};c:=rows[f[2]];a:=net.ParseIP(f[0]);if c==nil||a==nil||a.IsLinkLocalUnicast(){continue};switch f[len(f)-1]{case "REACHABLE","STALE","DELAY","PROBE","PERMANENT":default:continue};if a.To4()!=nil{has4[c.MAC]=true};c.IP=append(c.IP,f[0]);seen[f[0]]=true}
 for _,l:=range strings.Split(leases,"\n"){f:=strings.Fields(l);if len(f)<3{continue};c:=rows[f[1]];until,e:=strconv.ParseInt(f[0],10,64);if c!=nil&&e==nil&&(until==0||until>now)&&!has4[c.MAC]&&!seen[f[2]]&&net.ParseIP(f[2])!=nil{c.IP=append(c.IP,f[2]+" (DHCP)")}}
 for _,c:=range list{sort.Strings(c.IP)};sort.Slice(list,func(i,j int)bool{return list[i].MAC<list[j].MAC});return list
}
func snapshot()any{
 iw,_:=run("","/usr/sbin/iw","dev","wlan0","info");ssid,txeff:="","";for _,l:=range strings.Split(iw,"\n"){t:=strings.TrimSpace(l);if strings.HasPrefix(t,"ssid "){ssid=strings.TrimPrefix(t,"ssid ")};f:=strings.Fields(t);if len(f)>=2&&f[0]=="txpower"{txeff=f[1]}};txcfg:=read(txpath);if txcfg==""{txcfg="auto"}
 sta,e:=run("","/usr/sbin/iw","dev","wlan0","station","dump");fdb,_:=run("","/usr/sbin/bridge","fdb","show","br","br0");neigh,_:=run("","/usr/sbin/ip","neigh","show","dev","br0");cs:=clients(sta,fdb,neigh,read("/run/jz02-br0.leases"),time.Now().Unix());if read("/sys/class/net/usb0/carrier")=="1"{found:=false;for _,c:=range cs{if c.Port=="USB"{found=true}};if !found{cs=append(cs,&Client{"02:00:00:00:00:02","USB","链路已连接",[]string{}})}}
 temps:=map[string]float64{};zs,_:=filepath.Glob("/sys/class/thermal/thermal_zone*");for _,z:=range zs{v,err:=strconv.Atoi(read(z+"/temp"));if err==nil{temps[read(z+"/type")]=float64(v)/1000}}
 links:=map[string]string{};for _,n:=range []string{"br0","usb0","wlan0","wwan0","tailscale0"}{if _,err:=os.Stat("/sys/class/net/"+n);err==nil{links[n]=read("/sys/class/net/"+n+"/operstate")}}
 wan:="未连接";if i,err:=net.InterfaceByName("wwan0");err==nil{a,_:=i.Addrs();var modes []string;for _,v:=range a{ip,_,_:=net.ParseCIDR(v.String());if ip.IsGlobalUnicast(){if ip.To4()!=nil{modes=append(modes,"IPv4")}else{modes=append(modes,"IPv6")}}};if len(modes)>0{wan=strings.Join(modes," + ")}}
 return map[string]any{"ssid":ssid,"clients":cs,"wan":wan,"temps":temps,"links":links,"usb":read("/run/jz02-active"),"error":e!=nil,"result":read("/run/jz02-web-result"),"txcfg":txcfg,"txeff":txeff}
}
