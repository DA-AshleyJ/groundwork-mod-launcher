/* The truck and its drawbar share one radial action slot. The selected
 * circuit owns it. Bind through the game's nested equipment API so native
 * placement, save, reload and removal all use the same restraint. */
typedef struct {
    const TrackRow *table;
    Byte (*bind)(Byte *,unsigned,const Byte *,uint64_t,const float *,const float *,float,float,Byte);
    void (*remove)(Byte *,const uint64_t *,uint64_t);
    float (*height)(const Byte *,float,float);
} DrawbarApi;

static int valid_rotation(const float q[4]) {
    const float norm=q[0]*q[0]+q[1]*q[1]+q[2]*q[2]+q[3]*q[3];
    return norm>.99f && norm<1.01f;
}

static int at_drawbar_hook(const Byte *body,const float q[4],const float xyz[3],int attached) {
    float b[4];
    memcpy(b,body+0x178,sizeof b);
    if (!valid_rotation(b)) return 0;
    const float dot=q[0]*b[0]+q[1]*b[1]+q[2]*b[2]+q[3]*b[3];
    if (!(dot*dot>=.9924f)) return 0;
    if (!attached && (!small3(field3(body+0x194),.08f) || !small3(field3(body+0x1a0),.12f))) return 0;
    const HookVector pin=hv(0,1.127148f,4.473554f);
    const HookVector actual=plus3(field3(body+0x188),rotate_q(pin,b[0],b[1],b[2],b[3]));
    const HookVector hook=plus3(hv(xyz[0],xyz[1],xyz[2]),rotate_q(pin,q[0],q[1],q[2],q[3]));
    return small3(minus3(actual,hook),.27f);
}

__declspec(dllexport) void ManEquipmentTick(Byte *world,Byte *state,const TrackRow *tracks,const DrawbarApi *api) {
    const unsigned request=state[HOOK_BODY_REQUEST];
    ManHookBodyTick(world,state,tracks);
    if (!world || !api || !api->table || !api->height || !api->bind || !api->remove ||
        state[TARGET]!=1 || state[POWER]!=1 || state[FOCUS]!=1 || !state[READY] ||
        pointer(state+TICK_WORLD)!=world || world[GW_WORLD_ON_FOOT]) return;
    const uint64_t now=qword(world+GW_WORLD_TICK), owner=qword(world+GW_WORLD_ACTIVE_MACHINE);
    const uint64_t size=qword(world+GW_WORLD_FLEET_COUNT),count=qword(world+GW_WORLD_TRAILER_COUNT);
    Byte *fleet=pointer(world+GW_WORLD_FLEET), *records=pointer(world+GW_WORLD_TRAILERS);
    if (!fleet || !records || !count || count>512 || owner>=size || size>512 ||
        owner+1!=qword(state+OWNER) || now!=qword(state+TICK) || now-qword(state+OFFER_TICK)>1) return;
    Byte *truck=fleet+MACHINE_STRIDE*owner;
    const float axis=scalar(state+AXIS),speed=scalar(truck+0x5b4);
    if (pointer(state+ACTOR)!=truck || truck[0x607]!=1 || truck[0x604] || truck[0x616]!=9 ||
        !is_id(truck,8,"runtime-spawn-0-man8",20) || !(axis>=-.02f && axis<=.02f &&
        speed>=-.025f && speed<=.025f && scalar(truck+0x5e4)>=0 && scalar(truck+0x5e4)<=.001f)) return;
    Drag drag={0};
    if (!checked_drag(&drag,records,count,owner)) return;
    Byte *tr=drag.trailer;
    if (tr!=pointer(state+DRAG) || tr!=pointer(state+WITNESS) ||
        scalar(tr+GW_TRAILER_BED_PHASE)!=1.f || !small3(field3(tr+0x194),.08f)) return;

    /* World pose of the parked deck at the last authored sample. */
    const TrackRow *ground=api->table+TRACK_STEPS;
    float root[4],q[4],xyz[3];
    memcpy(root,tr+0x178,sizeof root);
    flatbed_multiply(root,ground->rotation,q);
    flatbed_rotate(root,ground->translation,xyz);
    for (unsigned i=0;i<3;++i) xyz[i]+=scalar(tr+0x188+4*i);
    if (!valid_rotation(root) || !valid_rotation(q) || !finite3(hv(xyz[0],xyz[1],xyz[2]))) return;
    const float gap=xyz[1]-.09075f-api->height(world+0x1958,xyz[0],xyz[2]);
    if (!(gap>=-.20f && gap<=.20f)) return;

    Byte *body=drag.flatbed;
    const unsigned action=body ? 4 : 3;
    if (body) {
        if (!at_drawbar_hook(body,q,xyz,1) || !available_body(records,count,body,tr)) return;
    } else {
        for (uint64_t i=0;i<count;++i) {
            Byte *candidate=records+i*GW_TRAILER_STRIDE;
            if (qword(candidate) || candidate[0x230] || candidate[0x232] ||
                !is_flatbed(candidate,0x48) || !at_drawbar_hook(candidate,q,xyz,0) ||
                !available_body(records,count,candidate,0)) continue;
            if (body) return;
            body=candidate;
        }
        if (!body) return;
        drag.flatbed=body;
    }
    if (!checked_flatbed_cargo(&drag,fleet,size,owner,records,count)) return;
    const uint64_t identity=body_key(tr)*1099511628211ULL ^ body_key(body);
    if (!identity) return;
    if (request==action && identity==qword(state+HOOK_BODY_REQUEST_KEY) &&
        pointer(state+HOOK_BODY_REQUEST_WORLD)==world && now-qword(state+HOOK_BODY_REQUEST_TICK)<=1) {
        if (action==3) {
            float mass=1800.f;
            if (dword(body+0x90)!=2) mass+=scalar(body+0xa4);
            const Byte *extra=pointer(body+0x60);
            for (uint64_t i=0;i<qword(body+0x68);++i) mass+=scalar(extra+0x38*i+0x1c);
            if (!(mass>=1800.f && mass<100000.f) ||
                api->bind(tr,2,pointer(body+0x48),qword(body+0x50),xyz,q,mass,0,1)!=0xe ||
                qword(tr+TRAILER_RESTRAINT_COUNT)!=1) return;
            put_pointer(state+BED,body);
        } else {
            const uint64_t key[4]={2,0,qword(body+0x48),qword(body+0x50)};
            api->remove(tr+0x70,key,1);
            if (qword(tr+TRAILER_RESTRAINT_COUNT)) return;
            put_pointer(state+BED,0);
        }
        /* Stay in parked coordinates. Only the restraint travels with the arm. */
        body[0x22c]=1;
        put_float(body+GW_TRAILER_BED_PHASE,0);
        for (unsigned offset=0x178;offset<=0x1ac;offset+=0x34) {
            memcpy(body+offset,q,sizeof q);
            memcpy(body+offset+16,xyz,sizeof xyz);
            for (unsigned j=28;j<52;j+=4) put_float(body+offset+j,0);
        }
        return;
    }
    put_pointer(state+HOOK_BODY_WORLD,world);
    put_u64(state+HOOK_BODY_TICK,now);
    put_u64(state+HOOK_BODY_KEY,identity);
    state[HOOK_BODY_OFFER]=(Byte)action;
}
