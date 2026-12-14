// Fixed logical coordinates, scaled as a unit on smaller windows.
static HFONT small,medium,large,digits,keys;
static const COLORREF coal=RGB(13,24,33),strip=RGB(21,37,48),muted=RGB(162,185,199),white=RGB(242,246,245),amber=RGB(255,178,53),mint=RGB(88,229,183),red=RGB(255,105,82),line=RGB(50,69,81);
static HFONT face(int h,int weight,const wchar_t *name){
 return CreateFontW(-h,0,0,0,weight,0,0,0,DEFAULT_CHARSET,0,0,ANTIALIASED_QUALITY,0,name);
}
static void setup_type(void){
 small=face(13,600,L"Segoe UI");medium=face(16,600,L"Segoe UI");large=face(22,700,L"Segoe UI");digits=face(46,700,L"Bahnschrift");keys=face(14,700,L"Segoe UI");
}
static void box(HDC dc,int x,int y,int w,int h,COLORREF c){
 RECT r={x,y,x+w,y+h};SetDCBrushColor(dc,c);FillRect(dc,&r,(HBRUSH)GetStockObject(DC_BRUSH));
}
static void textAt(HDC dc,int x,int y,const char* str,HFONT font,COLORREF color){
 SelectObject(dc,font);SetTextColor(dc,color);TextOutA(dc,x,y,str,(int)strlen(str));
}
static void keycap(HDC dc,int x,int y,const char *key,const char *label){
 int w=(int)strlen(key)*9+14;
 box(dc,x,y,w,21,RGB(47,65,78));box(dc,x,y+20,w,1,RGB(96,119,131));
 SetTextAlign(dc,TA_CENTER);textAt(dc,x+w/2,y+1,key,keys,white);SetTextAlign(dc,TA_LEFT);
 textAt(dc,x+w+7,y+1,label,keys,muted);
}
static void paint(HDC dc,Display d,int more){
 Desk l=d.levers;
 char msg[96];double mph=fabs(d.velocity)*2.236936;
 int stopped=mph<.012,emergency=l.emergency;
 SetBkMode(dc,TRANSPARENT);box(dc,0,0,WIDTH,HEIGHT+more*HELP,coal);
 box(dc,0,0,WIDTH,2,emergency?red:amber);
 // Class number and current viewpoint.
 textAt(dc,16,10,"GBRf",small,amber);
 textAt(dc,16,25,"66 792",large,white);
 textAt(dc,16,54,d.camera==2?"CAB A":d.camera==3?"CAB B":"EXTERIOR",small,muted);
 for(int x=95;x<=675;x+=(x==95?166:x==261?183:x==444?168:63))box(dc,x,14,1,52,line);
 snprintf(msg,sizeof(msg),"%.1f",mph);textAt(dc,110,18,msg,digits,white);
 textAt(dc,215,14,"MPH",small,muted);textAt(dc,215,37,l.direction>0?"FWD":l.direction<0?"REV":"N",medium,l.direction>0?mint:amber);
 textAt(dc,277,11,"POWER",small,muted);
 if(l.notch)snprintf(msg,sizeof(msg),"N%d",l.notch);else strcpy(msg,"IDLE");
 SetTextAlign(dc,TA_RIGHT);textAt(dc,427,7,msg,large,l.notch?amber:white);SetTextAlign(dc,TA_LEFT);
 for(int j=0;j<8;j++)box(dc,278+j*19,41,16,17,j<l.notch?amber:line);
 textAt(dc,460,11,"BRAKE",small,muted);
 if(emergency)strcpy(msg,"EMERG");else if(l.park)strcpy(msg,"PARK");else if(l.automatic)strcpy(msg,"AUTO");else snprintf(msg,sizeof(msg),"%d%%",(int)round(100*l.brake));
 SetTextAlign(dc,TA_RIGHT);textAt(dc,596,7,msg,large,l.brake>0||l.park?red:l.automatic?amber:white);SetTextAlign(dc,TA_LEFT);
 box(dc,460,41,136,17,l.automatic?amber:line);box(dc,460,41,(int)round(136*l.brake),17,red);
 textAt(dc,625,11,"LOAD",small,muted);
 snprintf(msg,sizeof(msg),"%d",(int)round(d.tonnes));textAt(dc,625,29,msg,large,white);textAt(dc,625,54,"tonnes",small,muted);
 int station=d.station;
 int target=station>=0?station:d.next.id;
 const char *place=target<0?"West buffers":stops[target].name;
 snprintf(msg,sizeof(msg),"%s   /   %s",place,station>=0?"AT STOP":d.direct?"DIRECT":"NEXT");
 textAt(dc,692,9,msg,medium,mint);
 if(l.ttl>0){
  const char* notices[]={"","Stop at idle to change","Points locked","Points set","Select F or R","B releases parking brake","Stop, then B to reset","Release brake first","Direct to end terminals","All stations","Stop to change service"};
  snprintf(msg,sizeof(msg),"%s",notices[l.notice]);
 }else if(emergency)strcpy(msg,stopped?"B to reset emergency brake":"Emergency brake applied");
 else if(l.park)strcpy(msg,"B to release parking brake");
 else if(station>=0 && needs_service(station,d.tonnes)){
  double amount=stops[station].loads?280-d.tonnes:d.tonnes;
  snprintf(msg,sizeof(msg),"%s stone   /   %d s",stops[station].loads?"Loading":"Unloading",(int)ceil(amount/28));
 }else if(stopped && !l.direction)strcpy(msg,"Select F or R");
 else if(station==3&&l.direction>0)strcpy(msg,"Empty   /   R to reverse");
 else if(station==0&&l.direction<0)strcpy(msg,"Loaded   /   F to return");
 else if(station>=0 && d.next.id>=0)snprintf(msg,sizeof(msg),"W to %s",stops[d.next.id].name);
 else if(d.next.id<0)snprintf(msg,sizeof(msg),"%.0f m to west stop",d.next.remaining);
 else snprintf(msg,sizeof(msg),"%.0f m   /   %s",d.next.remaining,stops[target].loads?"Load stone":"Unload stone");
 textAt(dc,692,30,msg,medium,l.ttl>0||emergency?amber:white);
 snprintf(msg,sizeof(msg),"%s   /   %s",d.route?"Siding":"Main",stopped&&d.x>-14?"A siding   D main":"Points locked");
 textAt(dc,692,53,msg,small,muted);
 box(dc,0,78,WIDTH,42,strip);box(dc,0,78,WIDTH,1,line);
 keycap(dc,15,88,"W S","Power + / -");keycap(dc,159,88,"Z","Idle");keycap(dc,233,88,"F N R","Reverser");
 keycap(dc,377,88,"SPACE","Brake");keycap(dc,503,88,"B","Park");keycap(dc,587,88,"X","Emergency");keycap(dc,717,88,"H","Horn");keycap(dc,808,88,"F2",more?"Close guide":"All controls");
 if(!more)return;
 box(dc,0,120,WIDTH,1,amber);
 textAt(dc,18,131,"TRACTION",small,amber);textAt(dc,345,131,"BRAKING AND STOPS",small,amber);textAt(dc,645,131,"ROUTE AND CAB",small,amber);
 const char *left[]={"F / N / R    Forward, neutral or reverse","Change at rest with power at idle.","W / S    Tap one notch or hold to step.","Z    Cut power and coast. Limit 31 mph."};
 const char *mid[]={"Space    Hold for service brake","B    Parking brake at a standstill","X    Emergency stop, then B to reset","T    All stops or direct at rest"};
 const char *right[]={"A / D    Siding or main when clear","C    Exterior views and cabs A / B","O    Lights       H    Two-tone horn","F1    Hide desk       E    Leave cab"};
 for(int j=0;j<4;j++){
  textAt(dc,18,155+j*25,left[j],medium,white);textAt(dc,345,155+j*25,mid[j],medium,white);textAt(dc,645,155+j*25,right[j],medium,white);
 }
}
