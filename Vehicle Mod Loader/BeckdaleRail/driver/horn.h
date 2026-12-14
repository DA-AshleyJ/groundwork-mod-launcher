// Original two-note air horn, mixed into the locomotive's existing volume-controlled output.
static volatile LONG sound_horn;
static double horn_age,horn_phase[2],horn_level[2];
static unsigned hiss_state=66792;
static int horn_previous;
static float air_horn(int on){
 if(on&&!horn_previous)horn_age=0;
 horn_previous=on;
 if(on)horn_age+=1./RATE;
 double output=0;
 for(int i=0;i<2;i++){
  int open=on&&(i?horn_age>.34:horn_age<.37);
  horn_level[i]+=(open-horn_level[i])*(open?.0016:.00046);
  if(horn_level[i]<.00001)continue;
  double env=horn_level[i];
  double hz=(i?293.66:391.995)*(.976+.024*env);
  horn_phase[i]+=6.28318530718*hz/RATE;
  if(horn_phase[i]>6.28318530718)horn_phase[i]-=6.28318530718;
  double a=horn_phase[i]+.019*sin(38*horn_age);
  hiss_state=hiss_state*1664525U+1013904223U;
  double noise=(int)(hiss_state>>16)/32768.-1;
  output+=env*(.47*sin(a)+.27*sin(2*a+.35)+.23*sin(3*a)+.14*sin(4*a+.7)+.11*sin(5*a+.22)+.06*sin(7*a)+noise*(.025+.11*(1-env)));
 }
 return (float)(output*14900);
}
