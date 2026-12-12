#pragma once
#include <stdint.h>

static inline int man_numbered_id(const unsigned char *name, uint64_t length,
                                  const char *prefix, unsigned prefix_length) {
    if (!name || length <= prefix_length || length > prefix_length + 20) return 0;
    for (unsigned i = 0; i < prefix_length; ++i) {
        if (name[i] != (unsigned char)prefix[i]) return 0;
    }
    for (unsigned i = prefix_length; i < length; ++i) {
        if (name[i] < '0' || name[i] > '9') return 0;
    }
    return 1;
}

enum { MAN_STANDARD=1, MAN_DROPSIDE, MAN_CAGE, MAN_BOLSTER };

static inline int man_cargo_style(const unsigned char *name,uint64_t length) {
    #define MAN_STYLE(id,style) if (man_numbered_id(name,length,"runtime-man-hooklift-" id "-",sizeof("runtime-man-hooklift-" id "-")-1)) return style
    MAN_STYLE("flatbed", MAN_STANDARD);
    MAN_STYLE("dropside", MAN_DROPSIDE);
    MAN_STYLE("cage", MAN_CAGE);
    MAN_STYLE("bolster", MAN_BOLSTER);
    #undef MAN_STYLE
    return 0;
}
