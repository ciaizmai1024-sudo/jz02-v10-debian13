/* Enable mac80211 AP multicast replication for WCN36xx. No daemon. */
#include <linux/nl80211.h>
extern unsigned if_nametoindex(const char *);
extern void _exit(int) __attribute__((noreturn));
extern void *nl_socket_alloc(void), *nlmsg_alloc(void);
extern int genl_connect(void *), genl_ctrl_resolve(void *,const char *);
extern void *genlmsg_put(void *,unsigned,unsigned,int,int,int,unsigned char,unsigned char);
extern int nla_put(void *,int,int,const void *), nl_send_auto(void *,void *), nl_wait_for_ack(void *);
void _start(void) {
 unsigned i=if_nametoindex("wlan0");
 void *s=nl_socket_alloc(), *m=nlmsg_alloc();
 if (!s || !m || !i || genl_connect(s)) _exit(1);
 int id=genl_ctrl_resolve(s,"nl80211");
 if (id<0 || !genlmsg_put(m,0,0,id,0,0,NL80211_CMD_SET_MULTICAST_TO_UNICAST,0)) _exit(2);
 if (nla_put(m,NL80211_ATTR_IFINDEX,sizeof i,&i) || nla_put(m,NL80211_ATTR_MULTICAST_TO_UNICAST_ENABLED,0,0)) _exit(3);
 if (nl_send_auto(s,m)<0) _exit(4);
 _exit(nl_wait_for_ack(s)?5:0);
}
