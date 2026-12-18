package main
import("crypto/ecdsa";"crypto/elliptic";"crypto/rand";"crypto/tls";"crypto/x509";"crypto/x509/pkix";"math/big";"net";"net/http";"strings";"testing";"time")
func TestSniff(t *testing.T){
 key,e:=ecdsa.GenerateKey(elliptic.P256(),rand.Reader);if e!=nil{t.Fatal(e)}
 t0:=time.Now().Add(-time.Hour)
 der,e:=x509.CreateCertificate(rand.Reader,&x509.Certificate{SerialNumber:big.NewInt(1),Subject:pkix.Name{CommonName:"jz02.home.arpa"},DNSNames:[]string{"jz02.home.arpa"},NotBefore:t0,NotAfter:t0.Add(time.Hour)},&x509.Certificate{SerialNumber:big.NewInt(1),Subject:pkix.Name{CommonName:"jz02.home.arpa"},IsCA:true,KeyUsage:x509.KeyUsageCertSign},key.Public(),key)
 if e!=nil{t.Fatal(e)}
 tlsConf=&tls.Config{Certificates:[]tls.Certificate{{Certificate:[][]byte{der},PrivateKey:key}},MinVersion:tls.VersionTLS12}
 ln,e:=net.Listen("tcp","127.0.0.1:0");if e!=nil{t.Fatal(e)}
 srv:=&http.Server{Handler:http.HandlerFunc(handle)}
 go srv.Serve(&sniffed{ln})
 defer srv.Close()
 get:=func(c net.Conn)string{c.Write([]byte("GET /api/status HTTP/1.0\r\nHost: 100.64.66.1:8080\r\n\r\n"));b:=make([]byte,40);n,_:=c.Read(b);return string(b[:n])}
 c,_:=net.Dial("tcp",ln.Addr().String());out:=get(c);c.Close()
 if !strings.HasPrefix(out,"HTTP/1.0 200")&&!strings.HasPrefix(out,"HTTP/1.1 200"){t.Fatalf("plain: %q",out)}
 c,_=net.Dial("tcp",ln.Addr().String());tc:=tls.Client(c,&tls.Config{InsecureSkipVerify:true});if e=tc.Handshake();e!=nil{t.Fatal(e)}
 st:=tc.ConnectionState();if st.PeerCertificates[0].Subject.CommonName!="jz02.home.arpa"{t.Fatal("cn")};if st.NegotiatedProtocol!=""{t.Fatal("alpn")}
 out=get(tc);tc.Close()
 if !strings.HasPrefix(out,"HTTP/1.0 200")&&!strings.HasPrefix(out,"HTTP/1.1 200"){t.Fatalf("tls: %q",out)}
 if c,_=net.Dial("tcp",ln.Addr().String());c!=nil{c.Close()}
}

