package main
import (
 "context"
 "crypto/subtle"
 _ "embed"
 "crypto/tls"
 "encoding/json"
 "fmt"
 "io"
 "net"
 "net/http"
 "os"
 "os/exec"
 "strings"
 "sync"
 "time"
)
//go:embed index.html
var page []byte
const sock="/run/jz02-settings.sock"
func read(path string)string{b,_:=os.ReadFile(path);return strings.TrimSpace(string(b))}
func run(input string,name string,args ...string)(string,error){ctx,cancel:=context.WithTimeout(context.Background(),25*time.Second);defer cancel();cmd:=exec.CommandContext(ctx,name,args...);cmd.Stdin=strings.NewReader(input);b,e:=cmd.Output();return string(b),e}
type Change struct{Token,SSID,Password,Power string}
var gate=make(chan struct{},1)
var cache struct{sync.Mutex; at time.Time; data []byte}
func status()[]byte{cache.Lock();defer cache.Unlock();if time.Since(cache.at)>5*time.Second{cache.data,_=json.Marshal(snapshot());cache.at=time.Now()};return cache.data}
func hostOK(h string)bool{host,port,err:=net.SplitHostPort(h);if err!=nil{return false};host=strings.TrimPrefix(strings.TrimSuffix(host,"]"),"[");if host!="100.64.66.1"&&host!="fd64:66::1"&&host!="jz02.home.arpa"{return false};return port=="8080"||port=="8443"}
func handle(w http.ResponseWriter,r *http.Request){
 h:=w.Header(); h.Set("Cache-Control","no-store");h.Set("X-Content-Type-Options","nosniff");h.Set("Referrer-Policy","no-referrer");h.Set("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
 if !hostOK(r.Host){http.Error(w,"Host",403);return}
 switch {
 case r.Method=="GET" && (r.URL.Path=="/"||r.URL.Path=="/status"):h.Set("Content-Type","text/html; charset=utf-8");w.Write(page)
 case r.Method=="GET" && r.URL.Path=="/api/status":h.Set("Content-Type","application/json");w.Write(status())
 case r.Method=="GET" && r.URL.Path=="/api/history":h.Set("Content-Type","text/plain; charset=utf-8");w.Write([]byte(history()))
 case r.Method=="POST" && (r.URL.Path=="/api/wifi"||r.URL.Path=="/api/txpower"):
 if r.TLS==nil || r.Header.Get("Origin")!="https://"+r.Host || r.Header.Get("Content-Type")!="application/json" {http.Error(w,"请从 HTTPS 管理页提交",403);return}
 select{case gate<-struct{}{}:defer func(){<-gate}();default:http.Error(w,"请稍后重试",429);return}
 tx:=r.URL.Path=="/api/txpower"
 var c Change;b,e:=io.ReadAll(http.MaxBytesReader(w,r.Body,1024));if e!=nil||json.Unmarshal(b,&c)!=nil||(tx&&!validTx(c))||(!tx&&!valid(c)){http.Error(w,"请检查参数格式（SSID、密码、功率档位或管理口令）",400);return}
 if !authorized(c.Token,read("/etc/jz02-web/token")){time.Sleep(time.Second);http.Error(w,"管理口令错误",403);return}
 conn,e:=net.DialTimeout("unix",sock,2*time.Second);if e!=nil{http.Error(w,"设置服务不可用",503);return};defer conn.Close();conn.SetDeadline(time.Now().Add(8*time.Second));json.NewEncoder(conn).Encode(c);var answer string
 if json.NewDecoder(conn).Decode(&answer)!=nil{http.Error(w,"设置服务繁忙，请检查状态",503);return}
 if tx{if strings.HasPrefix(answer,"已生效"){fmt.Fprint(w,answer)}else{http.Error(w,answer,409)};return}
 if answer!="已受理" && answer!="设置未变"{http.Error(w,answer,409);return};fmt.Fprint(w,answer)
 default:http.NotFound(w,r)
 }}
func authorized(got,want string)bool{return want!=""&&len(want)<=64&&subtle.ConstantTimeCompare([]byte(got),[]byte(want))==1}
func tail(s string,n int)string{ls:=strings.Split(strings.TrimRight(s,"\n"),"\n");if len(ls)>n{ls=ls[len(ls)-n:]};return strings.Join(ls,"\n")}
func history()string{t,_:=run("","/usr/bin/journalctl","-u","jz02-templog","-b","-n","60","-o","cat","-q","--no-pager");if t==""{b,_:=os.ReadFile("/root/temp_live.log");t=string(b)};h,_:=os.ReadFile(txhist);return "功率变更记录（UTC）：\n"+tail(string(h),25)+"\n\n温度采样（每 10 秒一条，近 60 条）：\n"+tail(t,60)+"\n"}
type pre struct{net.Conn;p []byte}
func(c *pre)Read(b []byte)(int,error){x:=0;if len(c.p)>0{x=copy(b,c.p);c.p=c.p[x:];if x==len(b){return x,nil};b=b[x:]};y,e:=c.Conn.Read(b);return x+y,e}
type sniffed struct{net.Listener}
func(l *sniffed)Accept()(net.Conn,error){c,e:=l.Listener.Accept();if e!=nil{return nil,e};c.SetReadDeadline(time.Now().Add(10*time.Second));b:=make([]byte,5);n,_:=io.ReadFull(c,b);c.SetReadDeadline(time.Time{});pc:=&pre{c,b[:n]};if n>0&&b[0]==0x16{return tls.Server(pc,tlsConf),nil};return pc,nil}
var tlsConf *tls.Config
func main(){if len(os.Args)>1{switch os.Args[1]{case "worker":worker();case "recover":recoverAP();case "txpower-apply":txpowerApplyMain()};return};if os.Getenv("LISTEN_FDS")!="4"{panic("socket activation required")};cert,e:=tls.LoadX509KeyPair("/etc/jz02-web/cert.pem","/etc/jz02-web/key.pem");if e!=nil{panic(e)};tlsConf=&tls.Config{Certificates:[]tls.Certificate{cert},MinVersion:tls.VersionTLS12,CurvePreferences:[]tls.CurveID{tls.X25519,tls.CurveP256}};for i:=3;i<7;i++{f:=os.NewFile(uintptr(i),"listen");l,e:=net.FileListener(f);f.Close();if e!=nil{panic(e)};go func(){s:=&http.Server{Handler:http.HandlerFunc(handle),ReadTimeout:6*time.Second,WriteTimeout:15*time.Second,IdleTimeout:25*time.Second,MaxHeaderBytes:8192,TLSConfig:tlsConf};if l.Addr().(*net.TCPAddr).Port==8443{panic(s.ServeTLS(l,"",""))};panic(s.Serve(&sniffed{l}))}()};select{}}
