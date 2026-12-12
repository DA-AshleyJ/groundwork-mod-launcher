#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <string>
#include <string_view>
#include <sstream>

namespace cab {
struct Values {
    int right=0, height=0, forward=0, degrees=0; // cm, degrees. 0 follows game FOV.
    bool valid() const {
        return right>=-80 && right<=80 && height>=-80 && height<=80 &&
               forward>=-100 && forward<=100 && (!degrees || (degrees>=20 && degrees<=120));
    }
    void move(float* eye) const {
        // Groundwork model space is +X left, +Y up, +Z towards the windscreen.
        eye[0]-=right*.01f;
        eye[1]+=height*.01f;
        eye[2]+=forward*.01f;
    }
    std::string encode() const {
        return std::to_string(right)+" "+std::to_string(height)+" "+
               std::to_string(forward)+" "+std::to_string(degrees);
    }
    static Values parse(const std::string& data) {
        std::istringstream in(data);
        Values v;
        char extra;
        if (!(in>>v.right>>v.height>>v.forward>>v.degrees) || (in>>extra) || !v.valid()) return {};
        return v;
    }
};

inline std::string model(unsigned kind,std::string_view id) {
    const std::string_view prefix="runtime-spawn-";
    if (id.substr(0,prefix.size())==prefix) {
        id.remove_prefix(prefix.size());
        const auto n=id.find_first_not_of("0123456789");
        if (n>0 && n<=20 && id[n]=='-') {
            id.remove_prefix(n+1);
            if (!id.empty() && id.size()<=64 &&
                id.find_first_not_of("abcdefghijklmnopqrstuvwxyz0123456789-_")==id.npos)
                return "mod-"+std::string(id);
        }
    }
    return "stock-"+std::to_string(kind);
}

constexpr float rad=0.017453292519943295f;
struct Profile {
    std::string key;
    Values saved, current;
    int native=80;
    bool editing=false, failed=false;
    void select(std::string id, Values v) {
        key=id;
        saved=current=v;
        editing=failed=false;
    }
    void cancel() { current=saved; editing=failed=false; }
    void commit(bool ok) {
        failed=!ok;
        if(ok) { saved=current; editing=false; }
    }
    void fov(float& angle) {
        if(std::isfinite(angle) && angle>=.34f && angle<=2.1f)
            native=static_cast<int>(std::lround(angle/rad));
        if(current.degrees) angle=current.degrees*rad;
    }
    void zoom(int step) {
        current.degrees=std::clamp((current.degrees?current.degrees:native)+step,20,120);
    }
};
}
