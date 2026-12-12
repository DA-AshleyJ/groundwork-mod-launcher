#pragma once
#include <stdint.h>

/* Physics and drawing can have separate copies of a trailer. Snapshot all
   1..20 suffix digits, including leading zeroes, without retaining a pointer
   into an earlier world. Both callers already validated the full spawn ID. */
typedef struct { unsigned char pairs[10]; } SoilKey;

static SoilKey uk_soil_key(const unsigned char *record) {
    const unsigned prefix=sizeof("runtime-aggregate-tipper-")-1;
    const char *id;
    uint64_t len;
    memcpy(&id,record+0x48,sizeof id);
    memcpy(&len,record+0x50,sizeof len);
    SoilKey key;
    for (unsigned i=0;i<10;++i) {
        unsigned pos=prefix+2*i;
        unsigned a=pos<len?(unsigned)(id[pos]-'0'):15;
        unsigned b=pos+1<len?(unsigned)(id[pos+1]-'0'):15;
        key.pairs[i]=(unsigned char)((a<<4)|b);
    }
    return key;
}
