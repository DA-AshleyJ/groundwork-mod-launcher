// Native fixture. No external input, real player profiles or game saves.
#include "../cab_camera.cpp"
#include <cassert>
#include <iostream>
#include <filesystem>

int main(int argc,char** argv) {
    assert(argc==3);
    auto folder=std::filesystem::absolute(argv[1]);
    std::filesystem::create_directories(folder);
    SetEnvironmentVariableW(L"LOCALAPPDATA",folder.c_str());
    started=true;
    std::array<unsigned char,0x3300> world{};
    std::array<unsigned char,3*0x620> fleet{};
    auto put=[](unsigned char* dst,uintptr_t word){ memcpy(dst,&word,sizeof word); };
    put(world.data()+0x2e50,(uintptr_t)fleet.data());
    put(world.data()+0x2e58,3);
    world[0x31b3]=2;
    const char* names[]={"runtime-spawn-10-volvo-ec950el","runtime-spawn-11-volvo-ec530el",
                         "runtime-spawn-88-volvo-ec950el"};
    for(int i=0;i<3;++i) {
        auto record=fleet.data()+i*0x620;
        put(record+8,(uintptr_t)names[i]);
        put(record+16,strlen(names[i]));
        record[0x616]=25;
    }
    auto check=[&](int n,Values want) {
        float eye[]={1,2,3},angle=77*rad;
        auto record=fleet.data()+n*0x620;
        CabCamera(world.data(),record,eye,0);
        CabCamera(world.data(),record,&angle,1);
        assert(std::abs(eye[0]-(1-want.right*.01f))<.00001f);
        assert(std::abs(eye[1]-(2+want.height*.01f))<.00001f);
        assert(std::abs(eye[2]-(3+want.forward*.01f))<.00001f);
        assert(std::abs(angle-(want.degrees?want.degrees:77)*rad)<.00001f);
    };
    Values a={5,1,-1,82},b={-1,-5,5,76};
    if(std::string(argv[2])=="write") {
        check(0,{});
        assert(!editKey('C',false,false));
        assert(!editKey(VK_UP,false,false));
        editKey('C',true,false);
        editKey(VK_RIGHT,true,false);
        editKey(VK_PRIOR,false,false);
        editKey(VK_DOWN,false,false);
        editKey(VK_ADD,true,false);
        check(0,a);
        editKey(VK_RETURN,false,false);
        assert(!profile.editing && !profile.failed);
        check(1,{});
        editKey('C',true,false);
        editKey(VK_LEFT,false,false);
        editKey(VK_NEXT,true,false);
        editKey(VK_UP,true,false);
        editKey(VK_OEM_MINUS,false,false);
        check(1,b);
        editKey('C',true,false);
        assert(!profile.editing);
    }
    check(0,a); check(1,b); check(2,a);
    editKey('C',true,false); editKey(VK_HOME,false,false);
    check(2,{});
    editKey(VK_BACK,false,false);check(2,a);
    editKey('C',true,false); editKey(VK_RIGHT,false,false);
    check(1,b);assert(!profile.editing);
    check(2,a);
    world[0x31b3]=1; check(2,{});
    world[0x31b3]=2; world[0x100c]=1; check(2,{});
    world[0x100c]=0; put(world.data()+0x2e58,2); check(2,{});
    put(world.data()+0x2e58,3); put(fleet.data()+16,0);check(0,{});
    assert(profile.key=="stock-25");
    assert(model(25,"runtime-spawn-7-../invalid")=="stock-25");
    assert(model(18,"runtime-spawn-0-scania-xt-6x4")=="mod-scania-xt-6x4");
    assert(model(9,"runtime-spawn-0-man8")=="mod-man8");
    assert(Values::parse("1 2 3 900").encode()=="0 0 0 0");
    assert(Values::parse("1 2 3 70 x").encode()=="0 0 0 0");
    editKey('C',true,false);
    for(int i=0;i<45;i++) {
        editKey(VK_LEFT,true,false); editKey(VK_UP,true,false);
        editKey(VK_NEXT,true,false); editKey(VK_OEM_PLUS,true,false);
    }
    assert(profile.current.encode()=="-80 -80 100 120");
    for(int i=0;i<45;i++) editKey(VK_SUBTRACT,true,false);
    assert(profile.current.degrees==20);
    std::cout<<"PASS "<<argv[2]<<" - profile switch, numbered spawns, position, lens, native fallback, bounds\n";
}
