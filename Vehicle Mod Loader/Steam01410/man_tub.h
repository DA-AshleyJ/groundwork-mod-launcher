/* MAN tipper cargo lives in native world parcels. Their material, mass,
 * IDs and save records stay intact when switching trucks or dropping a tub. */
typedef struct { float q[4]; HookVector p; } ManTub;
typedef struct {
    uint64_t key,tick;
    ManTub previous;
    float volume;
} ManTubHistory;
_Static_assert(sizeof(ManTubHistory)==48,"MAN tub state");
static HookVector tub_local(ManTub t,HookVector p) {
    return rotate_q(minus3(p,t.p),-t.q[0],-t.q[1],-t.q[2],t.q[3]);
}
static HookVector tub_world(ManTub t,HookVector p) {
    return plus3(t.p,rotate_q(p,t.q[0],t.q[1],t.q[2],t.q[3]));
}
static int tub_frame(ManTub *t,const Byte *body,const TrackRow *track,float tip) {
    float root[4],base[4]={.019115714f,0,0,.999817312f};
    memcpy(root,body+0x178,16);
    HookVector pivot=hv(0,.2551685f,-.72357494f);
    if (qword(body)==1) {
        float phase=body[0x232]==2 ? 0 : scalar(body+GW_TRAILER_BED_PHASE);
        if (body[0x232]<2 || body[0x232]>5 || !(phase>=0 && phase<=1)) return 0;
        const TrackRow *row=track+10*HOOK_TRACK_COUNT+(unsigned)(phase*1024+.5f);
        memcpy(base,row->rotation,16);
        pivot=plus3(hv(row->translation[0],row->translation[1],row->translation[2]),
                   rotate_q(hv(0,.17f,.10f),base[0],base[1],base[2],base[3]));
    }
    float s,c,assembly[4];
    hook_yaw(-tip*.41887902f,&s,&c);
    float tilt[4]={s,0,0,c};
    flatbed_multiply(root,base,assembly);
    flatbed_multiply(assembly,tilt,t->q);
    t->p=plus3(field3(body+0x188),rotate_q(pivot,root[0],root[1],root[2],root[3]));
    float norm=0;
    for (unsigned i=0;i<4;i++) norm+=t->q[i]*t->q[i];
    return norm>.99f && norm<1.01f && finite3(t->p);
}
static float tub_limit(float x,float lo,float hi) {return x<lo?lo:x>hi?hi:x;}
__declspec(dllexport) void ManTubStep(Byte *world,Byte *state,const TrackRow *track,float dt) {
    if (!world || !state || !track || !(dt>0 && dt<=.25f)) return;
    const uint64_t n=qword(world+GW_WORLD_TRAILER_COUNT),m=qword(world+GW_WORLD_FLEET_COUNT);
    Byte *records=pointer(world+GW_WORLD_TRAILERS),*fleet=pointer(world+GW_WORLD_FLEET);
    if (m>512 || n>512 || !fleet || (n && !records)) return;
    const uint64_t tick=qword(world+GW_WORLD_TICK);
    Byte *a=world+GW_WORLD_PARTICLES;
    const uint64_t count=qword(a+16);
    if (count>100000 || qword(a+0x28)!=count || qword(a+0x58)!=count ||
        qword(a+0x70)!=count || qword(a+0x1d8)!=count) return;
    HookVector *pos=(HookVector*)pointer(a+8),*vel=(HookVector*)pointer(a+0x20);
    const float *vol=(const float*)pointer(a+0x50),*rad=(const float*)pointer(a+0x68);
    const Byte *phase=pointer(a+0x1d0);
    if (count && (!pos || !vel || !vol || !rad || !phase)) return;
    ManTubHistory *history=(ManTubHistory*)(state+0x198);
    for (uint64_t i=0;i<n;i++) {
        Byte *body=records+i*GW_TRAILER_STRIDE;
        if (body[0x230]!=0 || !is_tipper(body) || qword(body)>1) continue;
        Byte *truck=0;
        float tip=0;
        if (qword(body)) {
            uint64_t index=qword(body+8);
            if (index>=m) continue;
            truck=fleet+index*MACHINE_STRIDE;
            if (truck[0x616]!=9 || !is_id(truck,8,"runtime-spawn-0-man8",20)) continue;
            if (body[0x232]==2) tip=scalar(truck+0x5e4);
            if (!(tip>=0 && tip<=1)) continue;
        }
        ManTub now;
        if (!tub_frame(&now,body,track,tip)) continue;
        ManTub prev=now;
        const uint64_t key=body_key(body);
        if (history->key==key && tick-history->tick<=1) {
            if (tick==history->tick) continue;
            prev=history->previous;
        }
        float depth[6*13];
        for (int k=0;k<78;k++) ((volatile float*)depth)[k]=0;
        float sum=0;
        for (uint64_t j=0;j<count;j++) {
            if (phase[j] || !(vol[j]>.000001f && vol[j]<=1 && rad[j]>.005f && rad[j]<.6f)) continue;
            HookVector diff=minus3(pos[j],prev.p);
            if (!(dot3(diff,diff)<36)) continue;
            HookVector p=tub_local(prev,pos[j]);
            float r=rad[j];
            if (!(p.x>=-1.15f && p.x<=1.15f && p.z>=-.035f && p.z<=4.99f &&
                  p.y>=.23f && p.y<=1.57f && vel[j].y<=1.5f)) continue;
            if (tip>.43f) {
                p.z-=dt*(1.5f+3.2f*tip);
                if (p.z<=.05f) {
                    pos[j]=tub_world(now,hv(p.x,.36f+r,-.35f-r));
                    vel[j]=minus3(tub_world(now,hv(0,-.8f,-2.5f)),now.p);
                    continue;
                }
            }
            if (sum+vol[j]>11.51f) continue;
            p.x=tub_limit(p.x,-1.13f+r,1.13f-r);
            p.z=tub_limit(p.z,tip>.43f?.04f:.06f+r,4.92f-r);
            int cell=(int)((p.x+1.15f)*6/2.30f)+6*(int)(p.z*13/5);
            if (cell<0 || cell>=78) continue;
            if (tip<=.43f && depth[cell]>.8f) {
                int best=cell;
                for (int k=0;k<78;k++) if (depth[k]<depth[best]) best=k;
                if (depth[best]+.3f<depth[cell]) {
                    cell=best;
                    p.x=((best%6)-2.5f)*.36f;
                    p.z=.28f+(best/6)*.38f;
                }
            }
            p.y=.325f+r+tub_limit(depth[cell],0,1.13f-2*r);
            depth[cell]+=vol[j]*7.08f;
            pos[j]=tub_world(now,p);
            vel[j]=hv(0,0,0);
            sum+=vol[j];
        }
        if (truck) {
            /* Only publish a reading. Do not insert a duplicate load into
             * the K440 cargo grid. Leave existing grid loads alone. */
            if (sum>0 || (key==history->key && history->volume>0))
                put_float(truck+0x5e8,sum);
            history->key=key;
            history->tick=tick;
            history->previous=now;
            history->volume=sum;
        }
    }
}
