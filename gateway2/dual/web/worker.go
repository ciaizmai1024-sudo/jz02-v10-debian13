package main
import("encoding/json";"errors";"fmt";"io";"os";"path/filepath";"strconv";"strings";"syscall";"time";"unicode";"unicode/utf8")
const profile="/etc/NetworkManager/system-connections/hotspot.nmconnection"
const backup="/etc/jz02-web/previous"
const pending="/etc/jz02-web/pending"
const result="/run/jz02-web-result"
const uuid="bf06e68e-a16c-4439-b25f-e506409d844f"
const txpath="/etc/jz02-web/txpower"
const txhist="/etc/jz02-web/txpower-history"
func pskOf(raw string)string{sec:=false;for _,l:=range strings.Split(raw,"\n"){if strings.HasPrefix(l,"["){sec=l=="[wifi-security]";continue};if sec&&strings.HasPrefix(l,"psk="){v:=l[4:];var o[]byte;for i:=0;i<len(v);i++{if v[i]=='\\'&&i+1<len(v){if v[i+1]=='s'{o=append(o,' ');i++;continue};if v[i+1]=='\\'{o=append(o,'\\');i++;continue}};o=append(o,v[i])};return string(o)}};return ""}
func apPsk()string{b,e:=os.ReadFile(profile);if e!=nil{return ""};return pskOf(string(b))}
func validTx(c Change)bool{switch c.Power{case "auto","0","300","500","800","1000","1500","2000":default:return false};return len(c.Token)<=64}
func phyName(tries int)(string,error){for i:=0;i<tries;i++{if n:=read("/sys/class/net/wlan0/phy80211/name");n!=""{return n,nil};if i+1<tries{time.Sleep(time.Second)}};return "",errors.New("wlan0 PHY 未在限时内出现")}
func devTxpower()(float64,bool){out,_:=run("","/usr/sbin/iw","dev","wlan0","info");return parseTx(out)}
func parseTx(out string)(float64,bool){for _,l:=range strings.Split(out,"\n"){f:=strings.Fields(strings.TrimSpace(l));if len(f)>=2&&f[0]=="txpower"{v,e:=strconv.ParseFloat(f[1],64);if e==nil{return v,true}}};return 0,false}
func applyPhy(phy,mode string)error{if mode=="auto"{_,e:=run("","/usr/sbin/iw","phy",phy,"set","txpower","auto");return e};_,e:=run("","/usr/sbin/iw","phy",phy,"set","txpower","limit",mode);return e}
func txLog(s string){f,e:=os.OpenFile(txhist,os.O_APPEND|os.O_CREATE|os.O_WRONLY,0644);if e!=nil{return};defer f.Close();f.WriteString(time.Now().UTC().Format("2006-01-02 15:04:05")+" "+s+"\n")}
func doTx(mode string,tries int)string{prev:=read(txpath);if prev==""{prev="auto"};phy,err:=phyName(tries);if err!=nil{txLog("mode="+mode+" FAIL "+err.Error());return "无线设备暂不可用，未改动"}
 cerr:=applyPhy(phy,mode);time.Sleep(300*time.Millisecond);eff,ok:=devTxpower()
 good:=cerr==nil&&ok;if good&&mode!="auto"{t,_:=strconv.Atoi(mode);d:=eff*100-float64(t);if d<0{d=-d};good=d<=10}
 if good{save(txpath,[]byte(mode),0644);txLog("mode="+mode+" prev="+prev+" ok eff="+fmt.Sprintf("%.2f",eff));return "已生效（驱动报告 "+fmt.Sprintf("%.2f",eff)+" dBm）"}
 applyPhy(phy,prev);time.Sleep(200*time.Millisecond);peff,pok:=devTxpower();save(txpath,[]byte(prev),0644)
 reason:="";if cerr!=nil{reason=": iw 命令失败"};if !ok{reason+="：无法读取驱动功率"};if ok&&mode!="auto"{reason+="：驱动报告 "+fmt.Sprintf("%.2f",eff)+" dBm"}
 msg:="设置失败"+reason+"，已回退到 "+prev;if pok{msg+="（当前 "+fmt.Sprintf("%.2f",peff)+" dBm）"};txLog("mode="+mode+" prev="+prev+" FAIL"+reason);return msg}
func txpowerApplyMain(){fmt.Println(doTx(readOrDefault(txpath,"auto"),30))}
func readOrDefault(p,def string)string{if v:=read(p);v!=""{return v};return def}
func valid(c Change)bool{if !utf8.ValidString(c.SSID)||len(c.SSID)<1||len(c.SSID)>32||strings.TrimSpace(c.SSID)!=c.SSID||strings.IndexFunc(c.SSID,unicode.IsControl)>=0||strings.ContainsAny(c.SSID,";\\")||len(c.Token)>64{return false};if c.Password!=""{if len(c.Password)<8||len(c.Password)>63{return false};for _,ch:=range c.Password{if ch<32||ch>126{return false}}};return true}
func update(raw string,c Change)(string,bool){lines:=strings.Split(raw,"\n");section:="";s,p:=0,0;ok:=false;for i,l:=range lines{if strings.HasPrefix(l,"["){section=l};switch{case section=="[connection]"&&l=="uuid="+uuid:ok=true;case section=="[wifi]"&&strings.HasPrefix(l,"ssid="):s++;lines[i]="ssid="+c.SSID;case section=="[wifi-security]"&&strings.HasPrefix(l,"psk="):p++;if c.Password!=""{lines[i]="psk="+strings.NewReplacer("\\","\\\\"," ","\\s").Replace(c.Password)}}};return strings.Join(lines,"\n"),ok&&s==1&&p==1}
func save(path string,data []byte,mode os.FileMode)error{dir:=filepath.Dir(path);f,e:=os.CreateTemp(dir,".jz02-*");if e!=nil{return e};defer os.Remove(f.Name());if _,e=f.Write(data);e==nil{e=f.Chmod(mode)};if e==nil{e=f.Sync()};ce:=f.Close();if e!=nil{return e};if ce!=nil{return ce};if e=os.Rename(f.Name(),path);e!=nil{return e};d,e:=os.Open(dir);if e!=nil{return e};defer d.Close();return d.Sync()}
func report(s string){save(result,[]byte(time.Now().UTC().Format("15:04:05 UTC")+" · "+s),0644)}
func recoverAP(){if _,e:=os.Stat(pending);os.IsNotExist(e){return};b,e:=os.ReadFile(backup);if e!=nil||save(profile,b,0600)!=nil{os.Exit(1)};os.Remove(pending);report("已恢复上次热点配置")}
func activate()bool{if _,e:=run("","/usr/bin/nmcli","-w","6","con","load",profile);e!=nil{return false};if _,e:=run("","/usr/bin/nmcli","-w","16","con","up","uuid",uuid,"ifname","wlan0");e!=nil{return false};time.Sleep(time.Second);_,e:=os.Stat("/sys/class/net/br0/brif/wlan0");v,_:=run("","/usr/sbin/iw","dev","wlan0","info");return e==nil&&strings.Contains(v,"type AP")}
func worker(){reply:=func(s string){json.NewEncoder(os.Stdout).Encode(s)};var c Change;want:=apPsk();if json.NewDecoder(io.LimitReader(os.Stdin,1024)).Decode(&c)!=nil||want==""||!authorized(c.Token,want){reply("热点密码错误");return};lock,e:=os.OpenFile("/run/jz02-web.lock",os.O_CREATE|os.O_RDWR,0600);if e!=nil||syscall.Flock(int(lock.Fd()),syscall.LOCK_EX|syscall.LOCK_NB)!=nil{reply("正在应用上次修改");return};defer lock.Close();if _,e=os.Stat(pending);!os.IsNotExist(e){reply("有未完成的修改，请通过 SSH 检查");return}
 if c.Power!=""{if !validTx(c){reply("参数无效");return};reply(doTx(c.Power,5));return}
 if !valid(c){reply("参数无效");return};b,e:=os.ReadFile(profile);raw:=string(b);v,ok:=update(raw,c);if e!=nil||!ok{reply("热点配置不匹配");return};if v==raw{reply("设置未变");return}
 checked,err:=run(v,"/usr/bin/nmcli","--offline","con","modify","connection.id","JZ02-V10");if err!=nil||!strings.Contains(checked,"uuid="+uuid)||!strings.Contains(checked,"port-type=bridge"){reply("NetworkManager 配置校验失败");return}
 if save(backup,b,0600)!=nil||save(pending,[]byte("1"),0600)!=nil{reply("备份失败");return};report("准备应用热点设置");reply("已受理");time.Sleep(2*time.Second)
 if save(profile,[]byte(v),0600)==nil&&activate(){os.Remove(pending);report("热点设置已生效");return};if save(profile,b,0600)==nil&&activate(){os.Remove(pending);report("应用失败，已恢复原配置");return};report("热点恢复失败，请使用 USB SSH 检查");fmt.Fprintln(os.Stderr,"AP recovery required")}
