/* Isolated body exchange for the checked MAN 0.1.4.10 world. No desktop keys
 * and no UI-side identity or distance owns a physical mutation. */
enum {
    HOOK_LINK=0x178, HOOK_BODY_OFFER=0x130, HOOK_BODY_REQUEST=0x131, HOOK_BODY_ENABLED=0x132,
    HOOK_BODY_HINT=0x133,
    HOOK_BODY_KEY=0x138, HOOK_BODY_TICK=0x140, HOOK_BODY_WORLD=0x148,
    HOOK_BODY_REQUEST_KEY=0x150, HOOK_BODY_REQUEST_TICK=0x158, HOOK_BODY_REQUEST_WORLD=0x160,
    HOOK_LOCK=7, HOOK_RELEASE=8, HOOK_TRACK_COUNT=1026
};

static int is_hook_body(const Byte *record) {
    return record[0x230] == 0 && (is_tipper(record) || is_flatbed(record, 0x48));
}

static Byte *owned_hook_body(const Byte *world, uint64_t owner, int *ambiguous) {
    const Byte *data=pointer(world+GW_WORLD_TRAILERS);
    const uint64_t count=qword(world+GW_WORLD_TRAILER_COUNT);
    Byte *result=0;
    *ambiguous=0;
    if (!data || !count || count>512) return 0;
    for (uint64_t i=0;i<count;++i) {
        Byte *record=(Byte *)(data+i*GW_TRAILER_STRIDE);
        if (qword(record)!=1 || qword(record+8)!=owner || record[0x230]!=0) continue;
        if (result || !is_hook_body(record)) { *ambiguous=1; return 0; }
        result=record;
    }
    return result;
}

/* Advisory only. Neither the key nor the radial reads these values as an offer. */
enum { HINT_NONE, HINT_BRAKE, HINT_LOWER, HINT_STOP, HINT_FIND_BODY,
       HINT_ALIGN, HINT_AMBIGUOUS, HINT_GROUND };
typedef struct { float x,y,z; } HookVector;
static HookVector hv(float x,float y,float z) { HookVector p={x,y,z}; return p; }
static HookVector plus3(HookVector a,HookVector b) { return hv(a.x+b.x,a.y+b.y,a.z+b.z); }
static HookVector minus3(HookVector a,HookVector b) { return hv(a.x-b.x,a.y-b.y,a.z-b.z); }
static float dot3(HookVector a,HookVector b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
static HookVector field3(const Byte *p) { return hv(scalar(p),scalar(p+4),scalar(p+8)); }
static int finite3(HookVector v) {
    return v.x>=-100000 && v.x<=100000 && v.y>=-100000 && v.y<=100000 && v.z>=-100000 && v.z<=100000;
}
static int small3(HookVector v,float speed) { return dot3(v,v)<=speed*speed; }
static HookVector rotate_q(HookVector p,float x,float y,float z,float w) {
    const float tx=2*(y*p.z-z*p.y),ty=2*(z*p.x-x*p.z),tz=2*(x*p.y-y*p.x);
    return hv(p.x+w*tx+y*tz-z*ty,p.y+w*ty+z*tx-x*tz,p.z+w*tz+x*ty-y*tx);
}
static void hook_yaw(float theta,float *sn,float *cs) {
    if (theta>3.14159265f) theta-=6.28318531f;
    if (theta < -3.14159265f) theta+=6.28318531f;
    float sign=1;
    if (theta>1.570796327f) { theta=3.141592654f-theta; sign=-1; }
    if (theta<-1.570796327f) { theta=-3.141592654f-theta; sign=-1; }
    const float k=theta*theta;
    *sn=theta*(1+k*(-.166666667f+k*(.00833333333f+k*(-.000198412698f+k*.000002755732f))));
    *cs=sign*(1+k*(-.5f+k*(.04166666667f+k*(-.00138888889f+k*.000024801587f))));
}
static uint64_t body_key(const Byte *body) {
    const Byte *name=pointer(body+0x48);
    uint64_t hash=14695981039346656037ULL;
    const uint64_t length=qword(body+0x50);
    if (!name || length==0 || length>64) return 0;
    for (uint64_t i=0;i<length;++i) hash=(hash^name[i])*1099511628211ULL;
    return hash;
}
/* Nested equipment has no truck hitch owner. Count the restraint as
 * ownership too, including when another carrier is parked nearby. */
static int available_body(const Byte *records,uint64_t count,const Byte *body,const Byte *allowed) {
    const char *id=(const char *)pointer(body+0x48);
    const uint64_t length=qword(body+0x50);
    if (!id || !length || length>64) return 0;
    for (uint64_t i=0;i<count;++i) {
        const Byte *other=records+i*GW_TRAILER_STRIDE;
        if (other!=body && is_id(other,0x48,id,(unsigned)length)) return 0;
        const uint64_t n=qword(other+TRAILER_RESTRAINT_COUNT);
        const Byte *entry=pointer(other+TRAILER_RESTRAINTS);
        if (n>512 || (n && !entry)) return 0;
        for (uint64_t j=0;j<n;++j,entry+=RESTRAINT_STRIDE)
            if (entry[0x40]==2 && is_id(entry,8,id,(unsigned)length) && other!=allowed) return 0;
    }
    return 1;
}
static int grounded_body_pose(const Byte *body,float sn,float cs,HookVector throat,int *near,int approach_lock) {
    const float x=scalar(body+0x178),y=scalar(body+0x17c),z=scalar(body+0x180),w=scalar(body+0x184);
    const float norm=x*x+y*y+z*z+w*w;
    if (!(norm>.99f && norm<1.01f)) return 0;
    HookVector deck=field3(body+0x188);
    if (approach_lock<0) deck=plus3(deck,rotate_q(hv(0,-.30760f,.02910f),x,y,z,w));
    if (!finite3(deck)) return 0;
    const HookVector forward=rotate_q(hv(0,0,1),x,y,z,w);
    const HookVector up=rotate_q(hv(0,1,0),x,y,z,w);
    /* Both parked bodies share the authored rear-roller origin and pickup:
     * (_BODY_BIND_AXLE + rotate(_BODY_BIND_XYZW,(0,1.24,5.26))). */
    const HookVector bar=plus3(deck,rotate_q(hv(0,1.127148f,4.473554f),x,y,z,w));
    const HookVector e=minus3(bar,throat);
    if (dot3(e,e)<=4.f) *near=1; /* approach hint only, not a latch radius */
    /* The caller verifies a compatible MAN hooklift body. Pickup has a
       wider horizontal window; release keeps the original limits. */
    const int assist=approach_lock>0;
    const float yaw_cos=assist ? .93969262f : .978f; /* 20 degrees */
    /* A rigidly seated record carries the stock trailer's calculated axle
     * velocity even while the braked truck and its deck are stationary.
     * Only loose pickups and pre-seat releases need the loose-body check. */
    if (approach_lock>=0 && (!small3(field3(body+0x194),.08f) ||
            !small3(field3(body+0x1a0),.12f))) return 0;
    if (!(up.y>.987f && forward.x*sn+forward.z*cs>yaw_cos)) return 0;
    const float lateral=cs*e.x-sn*e.z, length=sn*e.x+cs*e.z;
    /* Capture deadbands, not a search radius. Refuse a gap or sideways body. */
    const float along=assist ? 1.f : .10f;
    const float across=assist ? 1.f : .12f;
    return lateral>=-across && lateral<=across && length>=-along && length<=along && e.y>=-.07f && e.y<=.07f;
}

__declspec(dllexport) void ManHookBodyTick(Byte *world,Byte *state,const TrackRow *tracks) {
    state[HOOK_BODY_ENABLED]=1;
    state[HOOK_BODY_OFFER]=0;
    state[HOOK_BODY_HINT]=HINT_NONE;
    put_u64(state+HOOK_BODY_KEY,0);
    put_u64(state+HOOK_BODY_TICK,0);
    put_u64(state+HOOK_BODY_WORLD,0);
    const unsigned request=state[HOOK_BODY_REQUEST];
    const uint64_t key=qword(state+HOOK_BODY_REQUEST_KEY), tick=qword(state+HOOK_BODY_REQUEST_TICK);
    const Byte *request_world=pointer(state+HOOK_BODY_REQUEST_WORLD);
    state[HOOK_BODY_REQUEST]=0;
    put_pointer(state+HOOK_LINK,0);
    if (!world || !tracks || world[GW_WORLD_ON_FOOT]) return;
    const uint64_t owner=qword(world+GW_WORLD_ACTIVE_MACHINE),now=qword(world+GW_WORLD_TICK);
    const uint64_t count=qword(world+GW_WORLD_FLEET_COUNT),bodies=qword(world+GW_WORLD_TRAILER_COUNT);
    Byte *fleet=pointer(world+GW_WORLD_FLEET), *records=pointer(world+GW_WORLD_TRAILERS);
    if (!fleet || owner>=count || count>512 || bodies>512 || (bodies && !records)) return;
    Byte *truck=fleet+owner*MACHINE_STRIDE;
    if (truck[0x604] || truck[0x616]!=9 || qword(truck)>>63 ||
        !is_id(truck,8,"runtime-spawn-0-man8",20)) return;
    /* A detached deck with stale lift travel gets pushed below the surface
     * by the native solver. Leave pose, ownership and cargo to the game. */
    for (uint64_t i=0;i<bodies;++i) {
        Byte *record=records+i*GW_TRAILER_STRIDE;
        if (qword(record) || (record[0x232]!=0 && record[0x232]!=4) || !is_hook_body(record)) continue;
        const float travel=scalar(record+GW_TRAILER_BED_PHASE);
        if (travel>0 && travel<=1) {
            put_float(record+GW_TRAILER_BED_PHASE,0.f);
            record[0x232]=0;
        }
    }
    int ambiguous;
    Byte *body=owned_hook_body(world,owner,&ambiguous);
    if (body && !ambiguous && body[0x232]>=2 && body[0x232]<=5) {
        const float saved=scalar(body+GW_TRAILER_BED_PHASE);
        if (!(saved>=0 && saved<=1)) return;
        put_pointer(state+HOOK_LINK,body);
        /* Restore a saved in-flight transfer before accepting any input. */
        if (qword(state+HOOK_OWNER)!=owner+1) {
            put_float(state+HOOK_PHASE,body[0x232]==2 ? 0 : body[0x232]==4 ? 1 : saved);
            put_u64(state+HOOK_OWNER,owner+1);
        }
    }
    if (state[POWER]!=1 || state[TARGET]!=2 || state[FOCUS]!=1 ||
        pointer(state+ACTOR)!=truck || qword(state+OWNER)!=owner+1 || qword(state+HOOK_OWNER)!=owner+1 ||
        pointer(state+HOOK_WORLD)!=world || now-qword(state+HOOK_TICK)>1) return;
    /* Stamp advisory as well as actionable state. An offer still needs a body key. */
    put_u64(state+HOOK_BODY_TICK,now);
    put_pointer(state+HOOK_BODY_WORLD,world);
    if (scalar(state+HOOK_PHASE)!=1.f) { state[HOOK_BODY_HINT]=HINT_LOWER; return; }
    if (truck[0x607]!=1) { state[HOOK_BODY_HINT]=HINT_BRAKE; return; }
    const float speed=scalar(truck+0x5b4), axis=scalar(state+AXIS), heading=scalar(truck+0x5a0);
    if (!(speed>=-.025f && speed<=.025f && axis>=-.02f && axis<=.02f &&
          heading>=-6.28319f && heading<=6.28319f && scalar(truck+0x5e4)>=0 && scalar(truck+0x5e4)<=.001f)) {
        state[HOOK_BODY_HINT]=HINT_STOP; return;
    }
    const HookVector root=field3(truck+0x594);
    if (!finite3(root)) return;
    const TrackRow *q=tracks+3*HOOK_TRACK_COUNT+1024;
    const HookVector hook=plus3(rotate_q(hv(0,2.55f,1.4498014f),q->rotation[0],q->rotation[1],q->rotation[2],q->rotation[3]),
                                 hv(q->translation[0],q->translation[1],q->translation[2]));
    float sn,cs; hook_yaw(heading,&sn,&cs);
    const HookVector throat=plus3(root,hv(cs*hook.x+sn*hook.z,hook.y,-sn*hook.x+cs*hook.z));
    if (!finite3(throat)) return;
    if (ambiguous) { state[HOOK_BODY_HINT]=HINT_AMBIGUOUS; return; }
    int near=0;
    unsigned action=HOOK_RELEASE;
    int docked=0;
    if (body) {
        /* The owned record is at the chassis datum once the rigid solver has
         * run. Before its first step the record can still be at ground level. */
        docked=grounded_body_pose(body,sn,cs,throat,&near,-1);
        if (body[0x232]!=4 || scalar(body+GW_TRAILER_BED_PHASE)!=1.f ||
                (!docked && !grounded_body_pose(body,sn,cs,throat,&near,0))) {
            state[HOOK_BODY_HINT]=HINT_GROUND; return;
        }
    } else {
        action=HOOK_LOCK;
        for (uint64_t i=0;i<bodies;++i) {
            Byte *record=records+i*GW_TRAILER_STRIDE;
            if (qword(record) || (record[0x232]!=0 && record[0x232]!=4) || !is_hook_body(record) ||
                !grounded_body_pose(record,sn,cs,throat,&near,1)) continue;
            if (body) { state[HOOK_BODY_HINT]=HINT_AMBIGUOUS; return; }
            body=record;
        }
        if (!body) { state[HOOK_BODY_HINT]=near ? HINT_ALIGN : HINT_FIND_BODY; return; }
    }
    if (!available_body(records,bodies,body,0)) { state[HOOK_BODY_HINT]=HINT_AMBIGUOUS; return; }
    const uint64_t identity=body_key(body);
    if (!identity) return;
    if (request==action && key==identity && request_world==world && now-tick<=1) {
        /* The native low-loader capacity record is the ownership bit/owner pair;
         * mode 4 is the verified grounded hook state. Preserve both physical
         * poses and cargo; locking does not move or lift the body; the arm control still drives loading. */
        if (action==HOOK_LOCK) {
            put_u64(body,1);
            put_u64(body+8,owner);
            put_float(body+GW_TRAILER_BED_PHASE,1.f);
            body[0x232]=4;
        } else {
            if (docked) {
                const HookVector offset=rotate_q(hv(0,-.30760f,.02910f),scalar(body+0x178),
                        scalar(body+0x17c),scalar(body+0x180),scalar(body+0x184));
                const HookVector ground=plus3(field3(body+0x188),offset);
                memcpy(body+0x188,&ground,sizeof ground);
                memcpy(body+0x1bc,&ground,sizeof ground);
                const HookVector stationary={0,0,0};
                memcpy(body+0x194,&stationary,sizeof stationary);
                memcpy(body+0x1a0,&stationary,sizeof stationary);
                memcpy(body+0x1c8,&stationary,sizeof stationary);
                memcpy(body+0x1d4,&stationary,sizeof stationary);
            }
            if (is_tipper(body) && scalar(state+0x1c4)>0) {
                put_float(state+0x1c4,0.f);
            }
            put_u64(body,0);
            put_u64(body+8,0);
            put_float(body+GW_TRAILER_BED_PHASE,0.f);
            body[0x232]=0;
        }
        put_pointer(state+HOOK_LINK,action==HOOK_LOCK ? body : 0);
        body[0x22c]=1;
        return;
    }
    state[HOOK_BODY_OFFER]=(Byte)action;
    put_u64(state+HOOK_BODY_KEY,identity);
    put_u64(state+HOOK_BODY_TICK,now);
    put_pointer(state+HOOK_BODY_WORLD,world);
}
