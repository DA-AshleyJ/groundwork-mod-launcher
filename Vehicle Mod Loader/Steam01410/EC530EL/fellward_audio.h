/* Recorded crawler mixer, shared by the FW30X and FW46X. */
static double pump_pos,flow_pos,spill_pos;
static float next_take(const int16_t *data,double *pos,double rate){
    unsigned i=(unsigned)*pos;
    float v=take_sample(data,i,(i+1)%LOOP_FRAMES,(float)(*pos-i));
    *pos+=rate;
    if(*pos>=LOOP_FRAMES)*pos-=LOOP_FRAMES;
    return v;
}
static double middle_pos,high_pos;
static float pilot,pump_load,oil,arm_valve,tool_valve,gravity,rotation,tail,load_memory;
static float pressure_trim=.78f,lift_trim=.82f,inside_filter,track_filter;
static volatile LONG cmd_arm,cmd_down;
void fw_valves(float arm,float down){
    InterlockedExchange(&cmd_arm,(LONG)lrintf(1000*fminf(1,fabsf(arm))));
    InterlockedExchange(&cmd_down,(LONG)lrintf(1000*fminf(1,fabsf(down))));
}
#ifdef EC950_AUDIO_TEST
__declspec(dllexport) void fw_actions(int arm,int down,int volume){
    fw_valves(arm*.001f,down*.001f);
    InterlockedExchange(&requested_volume,volume);
}
#endif
static float follow(float v,float goal,float rise,float fall){
    return smooth(v,goal,goal>v?rise:fall);
}
static float sigmoid(float x){
    x=fmaxf(0,fminf(1,x));
    return x*x*(3.f-2.f*x);
}
static float layer(const int16_t *a,const int16_t *b,double *pos,double step,float outside){
    const unsigned i=(unsigned)*pos,j=i+1==LOOP_FRAMES?0:i+1;
    const float f=(float)(*pos-i);
    float x=take_sample(a,i,j,f),y=take_sample(b,i,j,f);
    *pos+=step;
    if(*pos>=LOOP_FRAMES)*pos-=LOOP_FRAMES;
    return ((1-outside)*x+outside*y)*(1.f+1.04f*outside*(1.f-outside));
}
static float hydraulics(const struct FellwardTakes *bank,float demand,float crowd,float slew,float arm,float down,float exterior,float pressure,float flow) {

    // Valve actuation precedes pump loading. Pressure drops more slowly on release.
    arm_valve=follow(arm_valve,arm,.00031f,.00019f);
    tool_valve=follow(tool_valve,crowd,.00039f,.00021f);
    gravity=follow(gravity,down,.00038f,.00021f);
    rotation=follow(rotation,slew,.0002f,.00011f);
    pilot=follow(pilot,demand,.00044f,.00028f);
    float force=fmaxf(pilot*(1.f-.41f*gravity-.12f*tool_valve),.51f*rotation);
    pump_load=follow(pump_load,force,.000165f,.000093f);
    oil=follow(oil,fmaxf(pilot,.30f*rotation),.00021f,.00015f);
    tail=follow(tail,fmaxf(0,pump_load-fmaxf(pilot,.51f*rotation)),.00056f,.000117f);
    pressure_trim=smooth(pressure_trim,pressure,.0006f);
    lift_trim=smooth(lift_trim,flow,.0006f);
    if(oil<.00003f && pump_load<.00003f && tail<.00003f)return 0;
    float whine=next_take(bank->pressure,&pump_pos,.77+.16*recording_load+.085*pump_load+.066*arm_valve+.11*tool_valve-.09*rotation);
    float valve=next_take(bank->flow,&flow_pos,.73+.15*oil+.125*gravity+.08*arm_valve-.064*tool_valve);
    float release=next_take(bank->release,&spill_pos,.78+.14*tail+.04*gravity);
    float a=(.71f+.15f*exterior)*pressure_trim*pump_load*whine;
    float b=(.38f+.17f*exterior)*lift_trim*oil*(.88f+.28f*gravity+.11f*arm_valve+.08f*tool_valve)*valve;
    float c=(.41f+.12f*exterior)*pressure_trim*tail*release;
    inside_filter=smooth(inside_filter,a+b+c,.184f);
    return (1-exterior)*inside_filter+exterior*(a+b+c);
}


static float fw_track_sample(const struct FellwardTakes *bank,float target) {
    track_speed=smooth(track_speed,target,target>track_speed?.00023f:.000134f);
    if(track_speed<.0001f) {
        if(target==0) track_speed=0;
        return 0;
    }
    const unsigned frame=(unsigned)track_frame;
    const unsigned next=frame+1==LOOP_FRAMES?0:frame+1;
    const float sample=bank->tracks[frame]+(float)(track_frame-frame)*
                       (bank->tracks[next]-bank->tracks[frame]);
    track_frame+=.44+.56*track_speed;
    if(track_frame>=LOOP_FRAMES) track_frame-=LOOP_FRAMES;
    return .64f*track_speed*(1.5f-.5f*track_speed)*sample;
}

static int fw_complete(const struct FellwardTakes *bank) {
    return bank->idle && bank->work && bank->tracks && bank->exterior_idle &&
           bank->exterior_work && bank->middle_in && bank->middle_out &&
           bank->pressure && bank->flow && bank->release;
}

/* Only called by the audio worker. A change of driver must not replay
   the last machine's travel speed, pump filter or remaining samples. */
static void reset_excavator_mix(void) {
    recording_frame=track_frame=pump_pos=flow_pos=spill_pos=middle_pos=high_pos=0;
    pilot=pump_load=oil=arm_valve=tool_valve=gravity=rotation=tail=load_memory=0;
    inside_filter=track_filter=track_speed=recording_load=recording_gain=drift=0;
    exterior_mix=0;
}

static void fw_render(int16_t *samples,size_t count,int active,const struct FellwardTakes *bank) {
    if(!fw_complete(bank) || (!active && recording_gain<.0001f)) {
        memset(samples,0,count*sizeof(*samples));
        return;
    }
    const float demand=(float)InterlockedCompareExchange(&requested_hydraulic,0,0)/1000.0f;
    const float swing=(float)InterlockedCompareExchange(&requested_slew,0,0)/1000.0f;
    const float track=(float)InterlockedCompareExchange(&requested_track,0,0)/1000.0f;
    const float bucket=(float)InterlockedCompareExchange(&requested_bucket,0,0)/1000.0f;
    const float volume=(float)InterlockedCompareExchange(&requested_volume,0,0)/1000.0f;
    const float pressure=(float)InterlockedCompareExchange(&loader_pressure_level,0,0)/1000.f;
    const float flow=(float)InterlockedCompareExchange(&loader_lift_level,0,0)/1000.f;
    const float arm=.001f*(float)InterlockedCompareExchange(&cmd_arm,0,0);
    const float down=.001f*(float)InterlockedCompareExchange(&cmd_down,0,0);
    float tool=fmaxf(demand,bucket);
    float lug=tool*(.71f-.23f*down-.11f*bucket-.055f*arm);
    float target=fminf(1,fmaxf(fmaxf(lug,.58f*swing),.92f*track)+.18f*fminf(tool,swing+track)+.085f*fminf(arm+bucket,tool));
    const int cab=InterlockedCompareExchange(&requested_cab,0,0)!=0;
    if(recording_gain<.0001f) exterior_mix=cab?0.0f:1.0f;
    for(size_t i=0;i<count;++i) {
        recording_gain=smooth(recording_gain,active?.43f*volume:0.0f,.00045f);
        // Hold some revs between operations instead of repeatedly restarting the idle.
        load_memory=follow(load_memory,active?target:0,.00016f,.000033f);
        recording_load=follow(recording_load,load_memory,.000097f,.000062f);
        float n=recording_load;
        exterior_mix=smooth(exterior_mix,cab?0.f:1.f,.000225f);
        float ext=sigmoid(exterior_mix);
        float m=sigmoid(n/.56f),h=sigmoid((n-.45f)/.55f);
        float lo=(1-m),hi=h,mid=m-h;
        float level=1.f/sqrtf(lo*lo+mid*mid+hi*hi);
        double rate=1+.91*n;
        float idle=layer(bank->idle,bank->exterior_idle,&recording_frame,fmin(1.245,rate),ext);
        float body=layer(bank->middle_in,bank->middle_out,&middle_pos,fmax(.78,fmin(1.21,rate/1.5)),ext);
        float work=layer(bank->work,bank->exterior_work,&high_pos,fmax(.79,rate/1.91),ext);
        float mixed=(lo*idle+mid*body+hi*work)*level;
        float wet=hydraulics(bank,active?tool:0,active?bucket:0,active?swing:0,active?arm:0,active?down:0,ext,pressure,flow);
        float tread=fw_track_sample(bank,active?track:0);
        track_filter=smooth(track_filter,tread,.153f);
        float mix=mixed+wet+(.61f*(1-ext)*track_filter+ext*tread);
        float y=mix*recording_gain;
        if(fabsf(y)>26400.f)y=copysignf(26400.f+6250.f*tanhf((fabsf(y)-26400.f)/6250.f),y);
        samples[i]=(int16_t)lrintf(y);
    }
}
