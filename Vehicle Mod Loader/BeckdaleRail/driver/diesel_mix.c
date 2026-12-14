// Uses the Groundwork project settings reader and WinMM output in mixer_io.h.
#include "mixer_io.h"
#include "horn.h"
static unsigned lengths[3];
static const int16_t *pcm[3];
static double phases[3];
static float level[3],rate[3]={1,.96f,.60f};
static volatile LONG power_milli,speed_milli;
static BOOL CALLBACK load_recording(PINIT_ONCE marker,void *parameter,void **context) {
 HMODULE m=NULL;
 if(!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS|GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
        (LPCWSTR)(const void *)&requested_volume,&m))return FALSE;
 for(int i=0;i<3;i++){
  pcm[i]=resource_pcm(m,101+i,&lengths[i]);
  if(!pcm[i] || lengths[i]<48000)return FALSE;
 }
 return TRUE;
}
static float next_voice(int i,float goal,float pitch,int silence) {
 float rise=(i==1?.000060f:.00044f),fall=silence?.0018f:(i==1?.000086f:.00048f);
 level[i]+=(goal-level[i])*(goal>level[i]?rise:fall);
 rate[i]+=(pitch-rate[i])*.00012f;
 unsigned a=(unsigned)phases[i],b=a+1==lengths[i]?0:a+1;
 float s=pcm[i][a]+(float)(phases[i]-a)*(pcm[i][b]-pcm[i][a]);
 phases[i]+=rate[i];
 if(phases[i]>=lengths[i])phases[i]-=lengths[i];
 return s*level[i];
}
static void train_render(int16_t *out,size_t count){
 const int active=requested_active && GetTickCount64()-(ULONGLONG)InterlockedCompareExchange64(&last_update_ms,0,0)<280;
 float gain=active?requested_volume*.001f:0;
 float speed=speed_milli*.001f,power=power_milli*.001f;
 float idle=gain*idle_level*.001f*(1-.76f*power);
 float work=gain*.69f*power;
 int blow=active && sound_horn;
 float wheels=gain*rolling_level*.001f*sqrtf(speed);
 for(size_t n=0;n<count;++n){
  float y=next_voice(0,idle,1.f,!gain)+next_voice(1,work,.965f+.11f*speed,!gain)+next_voice(2,wheels,.55f+.73f*speed,!gain);
  y+=gain*air_horn(blow);
  out[n]=(int16_t)lrintf(fminf(32767,fmaxf(-32767,y)));
 }
}
#include "mixer_output.h"
static BOOL CALLBACK start_train(PINIT_ONCE marker,void *parameter,void **context){
 if(!InitOnceExecuteOnce(&recording_once,load_recording,NULL,NULL))return FALSE;
 HANDLE thread=CreateThread(NULL,0,play,NULL,0,NULL);
 if(!thread)return FALSE;
 CloseHandle(thread);return TRUE;
}
void rail_sound(float throttle,float v,int brake,int blow){
 InterlockedExchange(&sound_horn,blow);
 float speed=fminf(1,fabsf(v)*.072f);
 float load=brake || throttle*v<=0?0:fminf(1,fabsf(throttle))*(.68f+.32f*sqrtf(speed));
 InterlockedExchange(&speed_milli,(LONG)lrintf(speed*1000));
 InterlockedExchange(&power_milli,(LONG)lrintf(load*1000));
 InterlockedExchange64(&last_update_ms,(LONG64)GetTickCount64());
 InterlockedExchange(&requested_active,1);
 InitOnceExecuteOnce(&once,start_train,NULL,NULL);
}
void rail_sound_off(void){InterlockedExchange(&sound_horn,0);InterlockedExchange(&requested_active,0);}

