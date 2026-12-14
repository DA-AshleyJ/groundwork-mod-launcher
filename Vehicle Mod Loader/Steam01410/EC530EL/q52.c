#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <math.h>
#include <stdint.h>
#include <string.h>


#include <stdio.h>
#include <stdlib.h>
typedef struct {float x,y,z;} CranePoint;
enum { BINDING_COUNT=32,PART_COUNT=115,FLEET=0x2e50,FLEET_COUNT=0x2e58,FLEET_RECORD_SIZE=0x620};
static const char *const part_names[PART_COUNT]={"wheel_rr","wheel_fr","front","bucket","hyd_tilt_rod","hyd_tilt_barrel","hyd_lift_rod_l","hyd_lift_rod_r","hyd_lift_barrel_l","hyd_lift_barrel_r","boom","hyd_tp_crank","hyd_tp_link","hyd_tp_dogbone","hyd_tp_guide","hyd_steer_rod_l","hyd_steer_rod_r","hyd_steer_barrel_l","hyd_steer_barrel_r","wheel_fl","body","wiper","wiper_blade","cab_lever_aux","cab_lever_lift","cab_lever_tilt","cab_needle_rev","cab_needle_speed","cab_pedal_brake","cab_pedal_throttle","cab_wheel","cab_lcd_d1a","cab_lcd_d1b","cab_lcd_d1c","cab_lcd_d1d","cab_lcd_d1e","cab_lcd_d1f","cab_lcd_d1g","cab_lcd_d2a","cab_lcd_d2b","cab_lcd_d2c","cab_lcd_d2d","cab_lcd_d2e","cab_lcd_d2f","cab_lcd_d2g","cab_lcd_d3a","cab_lcd_d3b","cab_lcd_d3c","cab_lcd_d3d","cab_lcd_d3e","cab_lcd_d3f","cab_lcd_d3g","cab_lcd_d4a","cab_lcd_d4b","cab_lcd_d4c","cab_lcd_d4d","cab_lcd_d4e","cab_lcd_d4f","cab_lcd_d4g","cab_lcd_d5a","cab_lcd_d5b","cab_lcd_d5c","cab_lcd_d5d","cab_lcd_d5e","cab_lcd_d5f","cab_lcd_d5g","cab_lcd_d6a","cab_lcd_d6b","cab_lcd_d6c","cab_lcd_d6d","cab_lcd_d6e","cab_lcd_d6f","cab_lcd_d6g","cab_lcd_d7a","cab_lcd_d7b","cab_lcd_d7c","cab_lcd_d7d","cab_lcd_d7e","cab_lcd_d7f","cab_lcd_d7g","cab_lcd_dirF","cab_lcd_dirN","cab_lcd_dirR","cab_lcd_eng1","cab_lcd_eng2","cab_lcd_eng3","cab_lcd_eng4","cab_lcd_eng5","cab_lcd_eng6","cab_lcd_eng7","cab_lcd_eng8","cab_lcd_eng9","cab_lcd_eng10","cab_lcd_eng11","cab_lcd_eng12","cab_lcd_hyd1","cab_lcd_hyd2","cab_lcd_hyd3","cab_lcd_hyd4","cab_lcd_hyd5","cab_lcd_hyd6","cab_lcd_hyd7","cab_lcd_hyd8","cab_lcd_hyd9","cab_lcd_hyd10","cab_lcd_hyd11","cab_lcd_hyd12","wheel_rl","lamp_front","lamp_work","lamp_tail","lamp_stop","lamp_reverse","lamp_marker","lamp_beacon"};
enum {N_wheel_rr,N_wheel_fr,N_front,N_bucket,N_hyd_tilt_rod,N_hyd_tilt_barrel,N_hyd_lift_rod_l,N_hyd_lift_rod_r,N_hyd_lift_barrel_l,N_hyd_lift_barrel_r,N_boom,N_hyd_tp_crank,N_hyd_tp_link,N_hyd_tp_dogbone,N_hyd_tp_guide,N_hyd_steer_rod_l,N_hyd_steer_rod_r,N_hyd_steer_barrel_l,N_hyd_steer_barrel_r,N_wheel_fl,N_body,N_wiper,N_wiper_blade,N_cab_lever_aux,N_cab_lever_lift,N_cab_lever_tilt,N_cab_needle_rev,N_cab_needle_speed,N_cab_pedal_brake,N_cab_pedal_throttle,N_cab_wheel,N_cab_lcd_d1a,N_cab_lcd_d1b,N_cab_lcd_d1c,N_cab_lcd_d1d,N_cab_lcd_d1e,N_cab_lcd_d1f,N_cab_lcd_d1g,N_cab_lcd_d2a,N_cab_lcd_d2b,N_cab_lcd_d2c,N_cab_lcd_d2d,N_cab_lcd_d2e,N_cab_lcd_d2f,N_cab_lcd_d2g,N_cab_lcd_d3a,N_cab_lcd_d3b,N_cab_lcd_d3c,N_cab_lcd_d3d,N_cab_lcd_d3e,N_cab_lcd_d3f,N_cab_lcd_d3g,N_cab_lcd_d4a,N_cab_lcd_d4b,N_cab_lcd_d4c,N_cab_lcd_d4d,N_cab_lcd_d4e,N_cab_lcd_d4f,N_cab_lcd_d4g,N_cab_lcd_d5a,N_cab_lcd_d5b,N_cab_lcd_d5c,N_cab_lcd_d5d,N_cab_lcd_d5e,N_cab_lcd_d5f,N_cab_lcd_d5g,N_cab_lcd_d6a,N_cab_lcd_d6b,N_cab_lcd_d6c,N_cab_lcd_d6d,N_cab_lcd_d6e,N_cab_lcd_d6f,N_cab_lcd_d6g,N_cab_lcd_d7a,N_cab_lcd_d7b,N_cab_lcd_d7c,N_cab_lcd_d7d,N_cab_lcd_d7e,N_cab_lcd_d7f,N_cab_lcd_d7g,N_cab_lcd_dirF,N_cab_lcd_dirN,N_cab_lcd_dirR,N_cab_lcd_eng1,N_cab_lcd_eng2,N_cab_lcd_eng3,N_cab_lcd_eng4,N_cab_lcd_eng5,N_cab_lcd_eng6,N_cab_lcd_eng7,N_cab_lcd_eng8,N_cab_lcd_eng9,N_cab_lcd_eng10,N_cab_lcd_eng11,N_cab_lcd_eng12,N_cab_lcd_hyd1,N_cab_lcd_hyd2,N_cab_lcd_hyd3,N_cab_lcd_hyd4,N_cab_lcd_hyd5,N_cab_lcd_hyd6,N_cab_lcd_hyd7,N_cab_lcd_hyd8,N_cab_lcd_hyd9,N_cab_lcd_hyd10,N_cab_lcd_hyd11,N_cab_lcd_hyd12,N_wheel_rl,N_lamp_front,N_lamp_work,N_lamp_tail,N_lamp_stop,N_lamp_reverse,N_lamp_marker,N_lamp_beacon};
static const CranePoint P_front={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_arm={0.000000000f,2.502480000f,0.864032000f};
static const CranePoint P_coupler={0.000000000f,0.331126000f,3.435371000f};
static const CranePoint P_tp_lug={0.000000000f,0.957269575f,3.613587059f};
static const CranePoint P_lift_rod_l={0.745999992f,1.384128516f,2.743418341f};
static const CranePoint P_lift_rod_r={-0.745999992f,1.384128516f,2.743418341f};
static const CranePoint P_tp_crank={0.000000000f,1.924129429f,1.999876617f};
static const CranePoint P_tilt_rod={0.000000000f,2.360559963f,2.125114613f};
static const CranePoint P_tp_link={0.000000000f,2.769089669f,2.168069833f};
static const CranePoint P_tp_dogbone={0.000000000f,1.566980827f,3.031919565f};
static const CranePoint P_tp_dog_front={0.000000000f,1.260745223f,3.290565240f};
static const CranePoint P_tp_dog_lug={0.000000000f,0.957269680f,3.613586648f};
static const CranePoint P_tp_guide={0.000000000f,0.617019089f,3.106905739f};
static const CranePoint P_drive_slip={0.000000000f,1.433883086f,0.424915488f};
static const CranePoint P_drive_stub_front={0.000000000f,1.433883086f,0.424915488f};
static const CranePoint P_lift_barrel_l={0.745999992f,1.687521749f,1.139690693f};
static const CranePoint P_lift_barrel_r={-0.745999992f,1.687521749f,1.139690693f};
static const CranePoint P_steer_rod_l={0.385247287f,1.211911488f,0.289197324f};
static const CranePoint P_steer_rod_r={-0.385247287f,1.211911488f,0.289197324f};
static const CranePoint P_tilt_barrel={0.000000000f,2.516037051f,0.596809473f};
static const CranePoint P_rear={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_cab_lever_aux={-0.350335972f,2.989832844f,-0.213124502f};
static const CranePoint P_cab_lever_aux_axis={-0.255135978f,2.989832844f,-0.213124502f};
static const CranePoint P_cab_lever_aux_knob={-0.350335972f,3.210570931f,-0.191033145f};
static const CranePoint P_cab_lever_lift={-0.458863994f,2.984207026f,-0.172445010f};
static const CranePoint P_cab_lever_lift_axis={-0.363663999f,2.984207026f,-0.172445010f};
static const CranePoint P_cab_lever_lift_knob={-0.458863994f,3.204945114f,-0.150353652f};
static const CranePoint P_cab_lever_tilt={-0.404599983f,2.987020050f,-0.192784756f};
static const CranePoint P_cab_lever_tilt_axis={-0.309399989f,2.987020050f,-0.192784756f};
static const CranePoint P_cab_lever_tilt_knob={-0.404599983f,3.207758137f,-0.170693398f};
static const CranePoint P_cab_needle_rev={0.096152003f,3.146636866f,0.187032187f};
static const CranePoint P_cab_needle_rev_axis={0.096152131f,3.146636636f,0.105112168f};
static const CranePoint P_cab_needle_speed={-0.096152003f,3.146636866f,0.187032187f};
static const CranePoint P_cab_needle_speed_axis={-0.096152166f,3.146637096f,0.105112070f};
static const CranePoint P_cab_pedal_brake={0.142800006f,2.601490256f,0.254368906f};
static const CranePoint P_cab_pedal_brake_axis={0.047600004f,2.601490256f,0.254368906f};
static const CranePoint P_cab_pedal_brake_pad={0.142800006f,2.737203260f,0.178164805f};
static const CranePoint P_cab_pedal_throttle={-0.199919994f,2.601490256f,0.254368906f};
static const CranePoint P_cab_pedal_throttle_axis={-0.295120002f,2.601490256f,0.254368906f};
static const CranePoint P_cab_pedal_throttle_pad={-0.199919994f,2.717943279f,0.178164805f};
static const CranePoint P_cab_seat={0.000000000f,2.572600284f,-0.302687002f};
static const CranePoint P_cab_wheel={0.000000000f,3.188920385f,0.024993125f};
static const CranePoint P_cab_wheel_axis={0.000000000f,3.267804894f,-0.021994277f};
static const CranePoint P_cab_wheel_knob={0.159618929f,3.220675040f,-0.072110488f};
static const CranePoint P_drive_stub_rear={0.000000000f,1.433882856f,0.188884238f};
static const CranePoint P_drive_tube={0.000000000f,1.433882856f,0.188884238f};
static const CranePoint P_steer_barrel_l={0.878292589f,1.211911258f,-0.501981875f};
static const CranePoint P_steer_barrel_r={-0.878292589f,1.211911258f,-0.501981875f};
static const CranePoint P_wiper={-0.285600011f,3.061804185f,0.311030332f};
static const CranePoint P_wiper_axis={-0.285600011f,3.045972547f,0.230224961f};
static const CranePoint P_wiper_blade={-0.285600011f,3.536752861f,0.243692734f};
static const CranePoint P_wiper_blade_axis={-0.285600011f,3.552584499f,0.324498105f};
static const CranePoint P_rear_axle={0.000000000f,1.210524147f,-1.817388027f};
static const CranePoint P_wheel_fl={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_wheel_fr={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_wheel_rl={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_wheel_rr={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_column={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_cab_fascia={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_cab_controls={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_cab_switches={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_cab_mount={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_cab_monitor={-0.378896002f,3.352630458f,0.090119492f};
static const CranePoint P_cab_lcd_face={-0.378895945f,3.352630229f,0.090119395f};
static const CranePoint P_cab_lcd_face_axis={-0.455949074f,3.352629999f,0.042009141f};
static const CranePoint P_cab_lcd_d1a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1a_axis={-0.390171470f,3.381749110f,0.093727012f};
static const CranePoint P_cab_lcd_d1b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1b_axis={-0.395209680f,3.373206491f,0.087139512f};
static const CranePoint P_cab_lcd_d1c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1c_axis={-0.391407516f,3.356121941f,0.082630430f};
static const CranePoint P_cab_lcd_d1d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1d_axis={-0.382566945f,3.347579552f,0.084708652f};
static const CranePoint P_cab_lcd_d1e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1e_axis={-0.377528651f,3.356121941f,0.091296152f};
static const CranePoint P_cab_lcd_d1f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1f_axis={-0.381330871f,3.373206720f,0.095805430f};
static const CranePoint P_cab_lcd_d1g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d1g_axis={-0.386369194f,3.364664560f,0.089217734f};
static const CranePoint P_cab_lcd_d2a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2a_axis={-0.410975923f,3.381749339f,0.080737363f};
static const CranePoint P_cab_lcd_d2b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2b_axis={-0.416014161f,3.373206950f,0.074150156f};
static const CranePoint P_cab_lcd_d2c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2c_axis={-0.412211941f,3.356122171f,0.069640781f};
static const CranePoint P_cab_lcd_d2d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2d_axis={-0.403371313f,3.347579552f,0.071718809f};
static const CranePoint P_cab_lcd_d2e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2e_axis={-0.398333104f,3.356121941f,0.078306309f};
static const CranePoint P_cab_lcd_d2f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2f_axis={-0.402135295f,3.373206720f,0.082815586f};
static const CranePoint P_cab_lcd_d2g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d2g_axis={-0.407173590f,3.364664331f,0.076227988f};
static const CranePoint P_cab_lcd_d3a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3a_axis={-0.434091828f,3.381749110f,0.066304160f};
static const CranePoint P_cab_lcd_d3b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3b_axis={-0.439130009f,3.373206491f,0.059716660f};
static const CranePoint P_cab_lcd_d3c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3c_axis={-0.435327817f,3.356121941f,0.055207578f};
static const CranePoint P_cab_lcd_d3d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3d_axis={-0.426487218f,3.347579552f,0.057285703f};
static const CranePoint P_cab_lcd_d3e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3e_axis={-0.421448923f,3.356122171f,0.063873203f};
static const CranePoint P_cab_lcd_d3f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3f_axis={-0.425251257f,3.373206720f,0.068382480f};
static const CranePoint P_cab_lcd_d3g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d3g_axis={-0.430289551f,3.364664331f,0.061794980f};
static const CranePoint P_cab_lcd_d4a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4a_axis={-0.481004447f,3.370958965f,0.032665879f};
static const CranePoint P_cab_lcd_d4b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4b_axis={-0.484716842f,3.364664331f,0.027812070f};
static const CranePoint P_cab_lcd_d4c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4c_axis={-0.481915012f,3.352075063f,0.024489023f};
static const CranePoint P_cab_lcd_d4d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4d_axis={-0.475401071f,3.345780888f,0.026020664f};
static const CranePoint P_cab_lcd_d4e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4e_axis={-0.471688676f,3.352075752f,0.030874473f};
static const CranePoint P_cab_lcd_d4f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4f_axis={-0.474490222f,3.364664560f,0.034197031f};
static const CranePoint P_cab_lcd_d4g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d4g_axis={-0.478202731f,3.358370156f,0.029343125f};
static const CranePoint P_cab_lcd_d5a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5a_axis={-0.496260878f,3.370958276f,0.023139805f};
static const CranePoint P_cab_lcd_d5b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5b_axis={-0.499973272f,3.364664560f,0.018285996f};
static const CranePoint P_cab_lcd_d5c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5c_axis={-0.497171556f,3.352075293f,0.014963242f};
static const CranePoint P_cab_lcd_d5d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5d_axis={-0.490657558f,3.345781348f,0.016494883f};
static const CranePoint P_cab_lcd_d5e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5e_axis={-0.486945050f,3.352075522f,0.021348496f};
static const CranePoint P_cab_lcd_d5f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5f_axis={-0.489746937f,3.364664331f,0.024671348f};
static const CranePoint P_cab_lcd_d5g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d5g_axis={-0.493459332f,3.358369926f,0.019817539f};
static const CranePoint P_cab_lcd_d6a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6a_axis={-0.511517422f,3.370958505f,0.013614023f};
static const CranePoint P_cab_lcd_d6b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6b_axis={-0.515229816f,3.364664101f,0.008760312f};
static const CranePoint P_cab_lcd_d6c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6c_axis={-0.512428157f,3.352075752f,0.005437656f};
static const CranePoint P_cab_lcd_d6d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6d_axis={-0.505913932f,3.345781118f,0.006968906f};
static const CranePoint P_cab_lcd_d6e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6e_axis={-0.502201708f,3.352075752f,0.011822812f};
static const CranePoint P_cab_lcd_d6f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6f_axis={-0.505003254f,3.364664331f,0.015145469f};
static const CranePoint P_cab_lcd_d6g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d6g_axis={-0.508715932f,3.358370156f,0.010291660f};
static const CranePoint P_cab_lcd_d7a={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7a_axis={-0.526774023f,3.370958505f,0.004088242f};
static const CranePoint P_cab_lcd_d7b={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7b_axis={-0.530486417f,3.364664560f,-0.000765469f};
static const CranePoint P_cab_lcd_d7c={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7c_axis={-0.527684587f,3.352075063f,-0.004088320f};
static const CranePoint P_cab_lcd_d7d={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7d_axis={-0.521170647f,3.345781348f,-0.002556777f};
static const CranePoint P_cab_lcd_d7e={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7e_axis={-0.517458082f,3.352075293f,0.002296836f};
static const CranePoint P_cab_lcd_d7f={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7f_axis={-0.520259855f,3.364664331f,0.005619590f};
static const CranePoint P_cab_lcd_d7g={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_d7g_axis={-0.523972306f,3.358370156f,0.000765781f};
static const CranePoint P_cab_lcd_dirF={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_dirF_axis={-0.456207144f,3.377253139f,0.050684434f};
static const CranePoint P_cab_lcd_dirN={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_dirN_axis={-0.456207144f,3.377253139f,0.050684434f};
static const CranePoint P_cab_lcd_dirR={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_dirR_axis={-0.456207144f,3.377253139f,0.050684434f};
static const CranePoint P_cab_lcd_eng1={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng1_axis={-0.426477770f,3.323301726f,0.047510312f};
static const CranePoint P_cab_lcd_eng2={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng2_axis={-0.434876479f,3.323301267f,0.042266074f};
static const CranePoint P_cab_lcd_eng3={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng3_axis={-0.443275216f,3.323301496f,0.037022129f};
static const CranePoint P_cab_lcd_eng4={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng4_axis={-0.451674038f,3.323301267f,0.031777988f};
static const CranePoint P_cab_lcd_eng5={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng5_axis={-0.460072831f,3.323301496f,0.026534141f};
static const CranePoint P_cab_lcd_eng6={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng6_axis={-0.468471568f,3.323301267f,0.021289902f};
static const CranePoint P_cab_lcd_eng7={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng7_axis={-0.476870390f,3.323301267f,0.016046055f};
static const CranePoint P_cab_lcd_eng8={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng8_axis={-0.485269184f,3.323301496f,0.010802109f};
static const CranePoint P_cab_lcd_eng9={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng9_axis={-0.493667978f,3.323301267f,0.005557871f};
static const CranePoint P_cab_lcd_eng10={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng10_axis={-0.502066828f,3.323301267f,0.000314023f};
static const CranePoint P_cab_lcd_eng11={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng11_axis={-0.510465565f,3.323301267f,-0.004929824f};
static const CranePoint P_cab_lcd_eng12={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_eng12_axis={-0.518864359f,3.323301267f,-0.010173867f};
static const CranePoint P_cab_lcd_hyd1={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd1_axis={-0.422475188f,3.305317156f,0.042763535f};
static const CranePoint P_cab_lcd_hyd2={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd2_axis={-0.430874039f,3.305317156f,0.037519590f};
static const CranePoint P_cab_lcd_hyd3={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd3_axis={-0.439272776f,3.305317156f,0.032275352f};
static const CranePoint P_cab_lcd_hyd4={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd4_axis={-0.447671541f,3.305317156f,0.027031504f};
static const CranePoint P_cab_lcd_hyd5={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd5_axis={-0.456070307f,3.305316926f,0.021787266f};
static const CranePoint P_cab_lcd_hyd6={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd6_axis={-0.464469214f,3.305317386f,0.016543516f};
static const CranePoint P_cab_lcd_hyd7={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd7_axis={-0.472867979f,3.305317615f,0.011299570f};
static const CranePoint P_cab_lcd_hyd8={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd8_axis={-0.481266773f,3.305317386f,0.006055527f};
static const CranePoint P_cab_lcd_hyd9={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd9_axis={-0.489665566f,3.305317156f,0.000811582f};
static const CranePoint P_cab_lcd_hyd10={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd10_axis={-0.498064417f,3.305317386f,-0.004432559f};
static const CranePoint P_cab_lcd_hyd11={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd11_axis={-0.506463097f,3.305317156f,-0.009676602f};
static const CranePoint P_cab_lcd_hyd12={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_cab_lcd_hyd12_axis={-0.514862004f,3.305317615f,-0.014920449f};
static const CranePoint P_cab_trim={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_service_details={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_bucket={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_stack_outlet={0.000000000f,1.586488352f,-0.873260000f};
static const CranePoint P_eye={0.000000000f,3.640140000f,-0.344056800f};
static const CranePoint P_body={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_boom={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_hyd_tilt_rod={0.000000000f,2.360559963f,2.125114613f};
static const CranePoint P_hyd_tilt_barrel={0.000000000f,2.516037051f,0.596809473f};
static const CranePoint P_hyd_lift_rod_l={0.745999992f,1.384128516f,2.743418341f};
static const CranePoint P_hyd_lift_rod_r={-0.745999992f,1.384128516f,2.743418341f};
static const CranePoint P_hyd_lift_barrel_l={0.745999992f,1.687521749f,1.139690693f};
static const CranePoint P_hyd_lift_barrel_r={-0.745999992f,1.687521749f,1.139690693f};
static const CranePoint P_hyd_tp_crank={0.000000000f,1.924129429f,1.999876617f};
static const CranePoint P_hyd_tp_link={0.000000000f,2.769089669f,2.168069833f};
static const CranePoint P_hyd_tp_dogbone={0.000000000f,1.566980827f,3.031919565f};
static const CranePoint P_hyd_tp_guide={0.000000000f,0.617019089f,3.106905739f};
static const CranePoint P_hyd_steer_rod_l={0.385247287f,1.211911488f,0.289197324f};
static const CranePoint P_hyd_steer_rod_r={-0.385247287f,1.211911488f,0.289197324f};
static const CranePoint P_hyd_steer_barrel_l={0.878292589f,1.211911258f,-0.501981875f};
static const CranePoint P_hyd_steer_barrel_r={-0.878292589f,1.211911258f,-0.501981875f};
static const CranePoint P_lamp_front={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_lamp_work={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_lamp_tail={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_lamp_stop={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_lamp_reverse={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_lamp_marker={0.000000000f,0.000000000f,0.000000000f};
static const CranePoint P_lamp_beacon={0.000000000f,0.000000000f,0.000000000f};
typedef struct {
    const void *ecs;
    uint64_t fleet_index;
    uint64_t root;
    uint64_t parts[PART_COUNT];
} VisualBinding;

typedef struct {
    float rotation[4];
    CranePoint translation;
    CranePoint scale;
} NativeTransform;

typedef struct {
    unsigned char *transform;
    unsigned char *changed;
} TransformColumn;

static SRWLOCK visual_lock = SRWLOCK_INIT;
static VisualBinding bindings[BINDING_COUNT];

static uint64_t u64(const unsigned char *address)
{
    uint64_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static uint32_t u32(const unsigned char *address)
{
    uint32_t value;
    memcpy(&value, address, sizeof(value));
    return value;
}

static unsigned char *ptr(const unsigned char *address)
{
    return (unsigned char *)(uintptr_t)u64(address);
}

/* Native descendant Name map, as searched by the drill setup at 0x3c07ded. */
static uint64_t find_named_entity(const unsigned char *node, uint64_t height, const char *name)
{
    const size_t length = strlen(name);
    if (height > 8)
        return 0;
    while (node != NULL) {
        uint16_t count;
        memcpy(&count, node + 0x16a, sizeof(count));
        if (count > 11)
            return 0;
        size_t index = 0;
        for (; index < count; ++index) {
            const unsigned char *key = node + 0x10 + index * 0x18;
            const size_t key_length = (size_t)u64(key + 8);
            const size_t common = length < key_length ? length : key_length;
            const char *key_name = (const char *)ptr(key);
            if (key_name == NULL)
                return 0;
            const int order = memcmp(name, key_name, common);
            if (order == 0 && length == key_length)
                return u64(node + 0x110 + index * 8);
            if (order < 0 || (order == 0 && length < key_length))
                break;
        }
        if (height == 0)
            break;
        --height;
        node = ptr(node + 0x170 + index * 8);
    }
    return 0;
}

static int entity_live(const unsigned char *world, uint64_t entity, const unsigned char **metadata)
{
    /* Mirrors Bevy 0.19's generation and location checks at 0x602f175. */
    const uint32_t index = ~(uint32_t)entity;
    if (index >= u64(world + 0x10))
        return 0;
    const unsigned char *entries = ptr(world + 0x08);
    if (entries == NULL)
        return 0;
    const unsigned char *entry = entries + (uint64_t)index * 24;
    if (u32(entry) == 0 || u32(entry + 0x10) != (uint32_t)(entity >> 32))
        return 0;
    *metadata = entry;
    return 1;
}

static TransformColumn transform_at(const unsigned char *world, uint64_t entity, uint64_t component)
{
    /* Table-backed Transform and change ticks follow 0x602f240 and 0x3f72727. */
    const TransformColumn none = {0};
    const unsigned char *metadata;
    if (!entity_live(world, entity, &metadata) || component >= u64(world + 0x28))
        return none;
    const uint32_t table_id = u32(metadata + 0x0c);
    const uint32_t row = ~u32(metadata + 0x04);
    if (table_id >= u64(world + 0x178))
        return none;
    const unsigned char *table = ptr(world + 0x170) + (uint64_t)table_id * 72;
    if (row >= u64(table + 0x10) || component >= u64(table + 0x40))
        return none;
    const uint64_t encoded = u64(ptr(table + 0x38) + component * 8);
    if (encoded == 0 || ~encoded >= u64(table + 0x20))
        return none;
    const unsigned char *column = ptr(table + 0x18) + ~encoded * 48;
    if (u64(column + 0x08) != 48)
        return none;
    return (TransformColumn){ptr(column + 0x10) + (uint64_t)row * 48,
                             ptr(column + 0x28) + (uint64_t)row * 4};
}

__declspec(dllexport) void Q52BindVisuals(const void *ecs, uint64_t fleet_index,
                                                     const void *tree, uint64_t height)
{
    if (ecs == NULL || fleet_index > INT32_MAX || !find_named_entity(tree,height,"!GWS_DFQ52_CAB!!"))
        return;
    const uint64_t root = find_named_entity(tree, height, "body");
    if (root == 0)
        return;

    VisualBinding candidate = {.ecs = ecs, .fleet_index = fleet_index, .root = root};
    for (unsigned part = 0; part < PART_COUNT; ++part) {
        candidate.parts[part] = find_named_entity(tree, height, part_names[part]);
        if (candidate.parts[part] == 0)
            return;
    }

    AcquireSRWLockExclusive(&visual_lock);
    VisualBinding *vacant = NULL;
    for (unsigned index = 0; index < BINDING_COUNT; ++index) {
        VisualBinding *binding = &bindings[index];
        if (binding->ecs == ecs && binding->fleet_index == fleet_index) {
            vacant = binding;
            break;
        }
        if (binding->ecs == NULL && vacant == NULL)
            vacant = binding;
    }
    if (vacant != NULL)
        *vacant = candidate;
    ReleaseSRWLockExclusive(&visual_lock);
}

static void write_transform(TransformColumn column, const NativeTransform *value, uint32_t tick)
{
    if (memcmp(column.transform, value, sizeof(*value)) == 0)
        return;
    memcpy(column.transform, value, sizeof(*value));
    memcpy(column.changed, &tick, sizeof(tick));
}

// Steam 0.1.4.10. Read vehicle_light_mode from the same tree as the native
// fixture renderer, while it owns its resource borrow. Cache values only.
typedef struct {
    uint64_t index, length;
    unsigned char name[64];
    unsigned mode;
} Q52Lamp;
static SRWLOCK lamp_lock = SRWLOCK_INIT;
static Q52Lamp lamp_state[BINDING_COUNT];
static unsigned lamp_count;

static unsigned lamp_tree_mode(const unsigned char *map, const Q52Lamp *p)
{
    if (!map) return 0;
    const unsigned char *node = ptr(map);
    uint64_t h = u64(map + 8);
    while (node && h <= 8) {
        uint16_t count;
        memcpy(&count, node + 0x1c2, 2);
        if (count > 11) return 0;
        unsigned i = 0;
        while (i < count && u64(node + 0x168 + i*8) < p->index) ++i;
        if (i < count && u64(node + 0x168 + i*8) == p->index) {
            const unsigned char *row = node + i*32;
            if (row[25] != 29 || row[24] > 3 || u64(row) >> 63 ||
                u64(row + 16) != p->length || !ptr(row+8) ||
                memcmp(ptr(row+8), p->name, (size_t)p->length)) return 0;
            return row[24];
        }
        if (!h) break;
        --h;
        node = ptr(node + 0x1c8 + i*8);
    }
    return 0;
}

__declspec(dllexport) void Q52LightSample(const unsigned char *fleet, uint64_t count,
                                         const unsigned char *modes)
{
    Q52Lamp next[BINDING_COUNT];
    unsigned n = 0;
    if (fleet && count <= 65536) {
        for (uint64_t i=0; i<count && n<BINDING_COUNT; ++i) {
            const unsigned char *r = fleet + i*FLEET_RECORD_SIZE;
            if (r[0x616]!=29 || r[0x604] || (u64(r)>>63)) continue;
            uint64_t len = u64(r + 16);
            const unsigned char *id = ptr(r + 8);
            if (!id || len < 27 || len > sizeof next[0].name ||
                memcmp(id,"runtime-spawn-",14) || memcmp(id+len-12,"-dunfell-q52",12)) continue;
            Q52Lamp *p = &next[n++];
            p->index = i;
            p->length = len;
            memcpy(p->name,id,(size_t)len);
            p->mode = lamp_tree_mode(modes,p);
        }
    }
    AcquireSRWLockExclusive(&lamp_lock);
    if (n) memcpy(lamp_state,next,n*sizeof *next);
    lamp_count = n;
    ReleaseSRWLockExclusive(&lamp_lock);
}

static unsigned q52_light_mode(uint64_t index,const unsigned char *r)
{
    unsigned mode = 0;
    AcquireSRWLockShared(&lamp_lock);
    for (unsigned i=0; i<lamp_count; ++i) {
        const Q52Lamp *p = &lamp_state[i];
        if (p->index==index && u64(r+16)==p->length && ptr(r+8) &&
            !memcmp(ptr(r+8),p->name,(size_t)p->length)) {
            mode = p->mode;
            break;
        }
    }
    ReleaseSRWLockShared(&lamp_lock);
    return mode;
}


typedef CranePoint V;
typedef NativeTransform T;
volatile LONG q52pitch,q52pitchAge,q52pitchIndex=-1;

static float pedal,brake,lift,tilt,aux,sweep,steer;
static int wiping,prev;
static float F(const unsigned char* r,int off){float x;memcpy(&x,r+off,4);return isfinite(x)?x:0;}
static float limit(float x,float a,float b){return fminf(b,fmaxf(a,x));}
static float key(const unsigned char* in,int id){
 if(!in)return 0;
 float val=0;
 for(int a=0;a<2;a++){
  int root=a?0x10c8:0x1080;
  unsigned char*n=ptr(in+root);
  uint64_t h=u64(in+root+8);
  while(n&&h<8){
   int len=n[a?0x36:0xa],i=0;if(len>11)break;
   unsigned char *k=n+(a?0x38:0xc);
   while(i<len&&k[i]<id)i++;
   if(i<len&&k[i]==id){val=fmaxf(val,a?F(n,8+4*i):1);break;}
   if(!h)break;
   h--;n=ptr(n+(a?0x48:0x18)+8*i);
  }
 }
 return limit(val,0,1);
}
extern void q52stats(const unsigned char*,const unsigned char*);
void q52controls(const unsigned char*ctx,const unsigned char*m,const unsigned char*in,float dt){
 q52stats(ctx,m);
 if(!m)return;
 float s=limit(dt*14,0,1),forward=key(in,15),reverse=key(in,16),speed=F(m,0x5b4);
 float stop=(speed>.3f&&reverse>.1f)||(speed<-.3f&&forward>.1f)?1.f:0.f;
 pedal+=(fmaxf(forward,reverse)*(1-stop)-pedal)*s;brake+=(fmaxf(stop,key(in,17))-brake)*s;
 lift+=(key(in,0)-key(in,1)-lift)*s;tilt+=(key(in,6)-key(in,7)-tilt)*s;
 aux+=(key(in,4)-key(in,5)-aux)*s;
 steer+=(key(in,18)-key(in,19)-steer)*s;
 DWORD pid=0;GetWindowThreadProcessId(GetForegroundWindow(),&pid);
 int pressed=pid==GetCurrentProcessId()&&(GetAsyncKeyState(VK_F8)&0x8000);
 if(pressed&&!prev)wiping=!wiping;
 prev=pressed;
 if(wiping||sweep>0){sweep+=dt*4.2f;if(sweep>=6.2831853f)sweep=wiping?sweep-6.2831853f:0;}
}
static V add(V a,V b){return (V){a.x+b.x,a.y+b.y,a.z+b.z};}
static V sub(V a,V b){return (V){a.x-b.x,a.y-b.y,a.z-b.z};}
static V mul(V a,float t){return (V){a.x*t,a.y*t,a.z*t};}
static float mag(V a){return sqrtf(a.x*a.x+a.y*a.y+a.z*a.z);}
static V rot(V a,float ang){float c=cosf(ang),s=sinf(ang);return (V){a.x,a.y*c-a.z*s,a.y*s+a.z*c};}
static V turn(V a,float ang){float c=cosf(ang),s=sinf(ang);return (V){a.x*c+a.z*s,a.y,a.z*c-a.x*s};}
static V X={1,0,0},Y={0,1,0},Z={0,0,1};
static T tr(V pos,V axis,float a){
 V v=mul(axis,sinf(a*.5f)/fmaxf(.00001f,mag(axis)));
 return (T){.rotation={v.x,v.y,v.z,cosf(.5f*a)},.translation=pos,.scale={1,1,1}};
}
static void pose(TransformColumn*c,int id,V pos,V axis,float a,unsigned tick){
 T t=tr(pos,axis,a);write_transform(c[id],&t,tick);
}
// The dial markings are on an inclined fascia. The supplied pointers
// were modelled upright. Tilt the complete sweep into the measured plane.
static T gauge(V centre,int speed,float fraction){
 const float dx=.952f,dy=.963f*.801f,dz=.8192f*.598f;
 const float rise=sqrtf(dy*dy+dz*dz);
 float face=atan2f(dz,dy);
 float dial=-.7853981634f+4.71238898f*limit(fraction,0,1);
 float aim=atan2f(rise*sinf(dial),dx*cosf(dial));
 float zero=atan2f(.963f*11.8545f,dx*(speed?-51.144f:51.144f));
 float angle=(aim-zero)*.5f;
 float sx=sinf(face*.5f),cx=cosf(face*.5f),sz=sinf(angle),cz=cosf(angle);
 // Bring the hub forward just enough for the pointer to clear the tick marks.
 centre.y+=.0018f*dz/rise;centre.z-=.0018f*dy/rise;
 return (T){.rotation={sx*cz,-sx*sz,cx*sz,cx*cz},.translation=centre,.scale={1.025f,1.025f,1.f}};
}
static V hinge(V a,V b,float ra,float rb){
 V q=sub(b,a);float d=fmaxf(mag(q),.000001f);q=mul(q,1/d);
 float l=limit((d*d+ra*ra-rb*rb)/(2*d),-ra,ra);
 return add(a,add(mul(q,l),mul((V){0,q.z,-q.y},sqrtf(fmaxf(0,ra*ra-l*l)))));
}
static float delta(V a,V b){return atan2f(a.y*b.z-a.z*b.y,a.y*b.y+a.z*b.z);}
static V arc(V a,V p,float angle){return add(p,rot(sub(a,p),angle));}
static float dot3(V a,V b){return a.x*b.x+a.y*b.y+a.z*b.z;}
static V cross3(V a,V b){return (V){a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
static V orbit(V v,V axis,float a){
 V n=mul(axis,1.f/fmaxf(.00001f,mag(axis)));
 return add(add(mul(v,cosf(a)),mul(cross3(n,v),sinf(a))),mul(n,dot3(v,n)*(1-cosf(a))));
}

// Cat980C puts the bucket mesh under a moving pin. Its own Transform
// contains just the inverse rest offset, even at full curl.
typedef struct {V x;float px;V y;float py;V z;float pz;V t;float pt;} WorldPose;
static int rigid_basis(const WorldPose *p){
 return fabsf(dot3(p->x,p->x)-1)<.002f && fabsf(dot3(p->y,p->y)-1)<.002f
  && fabsf(dot3(p->x,p->y))<.002f && mag(sub(cross3(p->x,p->y),p->z))<.002f;
}
static V world_pin(const WorldPose *p){
 return add(p->t,add(mul(p->y,P_coupler.y),mul(p->z,P_coupler.z)));
}
static const unsigned char *table_of(const unsigned char*w,uint64_t entity,uint32_t *row){
 const unsigned char *meta=NULL;
 // Component data can contain ordinary 64-bit values. Reject stale or
 // placeholder entity handles before using their table and row indices.
 if(!entity||!(uint32_t)entity||!entity_live(w,entity,&meta))return NULL;
 uint32_t id=u32(meta+0x0c);*row=~u32(meta+0x04);
 if(id>=u64(w+0x178)||!ptr(w+0x170))return NULL;
 const unsigned char *table=ptr(w+0x170)+(uint64_t)id*72;
 return *row<u64(table+0x10)&&ptr(table+0x38)&&ptr(table+0x18)?table:NULL;
}
static const unsigned char *data_column(const unsigned char*t,uint64_t id){
 if(id>=u64(t+0x40))return NULL;
 uint64_t encoded=u64(ptr(t+0x38)+id*8);
 if(!encoded||~encoded>=u64(t+0x20)||~encoded>UINT32_MAX)return NULL;
 const unsigned char *c=ptr(t+0x18)+~encoded*48;
 return ptr(c+0x10)?c:NULL;
}
static int bucket_pitch(VisualBinding*bind,uint64_t comp,float boom,float yaw,float *pitch){
 const unsigned char*w=bind->ecs;
 uint32_t rb=0,ru=0;
 const unsigned char*tb=table_of(w,bind->parts[N_boom],&rb);
 const unsigned char*tu=table_of(w,bind->parts[N_bucket],&ru);
 if(!tb||!tu||comp>=u64(w+0x28))return 0;
 V pin=arc(P_coupler,P_arm,boom);
 V pivot={0,.75667f,.070868f};
 V joint=add(pivot,turn(sub(pin,pivot),yaw));
 int measured=0;
 for(uint64_t i=0;i<u64(tu+0x40)&&i<u64(w+0x28);i++){
  const unsigned char*cu=data_column(tu,i);if(!cu)continue;
  // Prefer the current frame's ChildOf entity. Validate the parent
  // against the animated coupler before accepting its rotation.
  if(u64(cu+8)==8){
   uint64_t candidate=u64(ptr(cu+0x10)+(uint64_t)ru*8);
   uint32_t rp=0;
   if(candidate==bind->parts[N_bucket])continue;
   const unsigned char*tp=table_of(w,candidate,&rp);
   if(!tp)continue;
   const unsigned char*cp=data_column(tp,comp);
   if(!cp||u64(cp+8)!=48)continue;
   T t;memcpy(&t,ptr(cp+0x10)+(uint64_t)rp*48,sizeof t);
   float a=2*atan2f(t.rotation[0],t.rotation[3]);
   if(!isfinite(a))continue;
   if(mag(sub(t.translation,joint))<.012f || mag(sub(t.translation,pin))<.012f){
    *pitch=a;return 1;
   }
   if(mag(sub(t.translation,P_coupler))<.012f && fabsf(boom)>.012f){
    *pitch=boom+a;return 2;
   }
  }
  // If hierarchy differs, recover the exact relative pitch from the
  // last propagated GlobalTransform pair. This cancels slope and yaw.
  if(u64(cu+8)!=sizeof(WorldPose))continue;
  const unsigned char*cb=data_column(tb,i);
  if(!cb||u64(cb+8)!=sizeof(WorldPose))continue;
  WorldPose b,u;
  memcpy(&b,ptr(cb+0x10)+(uint64_t)rb*sizeof b,sizeof b);
  memcpy(&u,ptr(cu+0x10)+(uint64_t)ru*sizeof u,sizeof u);
  if(rigid_basis(&b)&&rigid_basis(&u)&&dot3(b.x,u.x)>.999f&&mag(sub(world_pin(&b),world_pin(&u)))<.1f){
   *pitch=boom+atan2f(dot3(b.z,u.y),dot3(b.y,u.y));measured=3;
  }
 }
 return measured;
}
static void linkages(TransformColumn*c,unsigned tick,float boom,float tip,float yaw){
 V A=P_arm,B=P_coupler,C=P_tp_crank,G=P_tp_guide,L=P_tp_lug,F=P_tp_dog_front,D=P_tp_dogbone,H=P_tp_link;
 V lug=arc(L,B,tip);
 V end=hinge(G,lug,mag(sub(F,G)),mag(sub(F,L)));
 float dog=delta(sub(F,L),sub(end,lug));
 V dogpin=add(lug,rot(sub(D,L),dog));
 V upper=hinge(C,dogpin,mag(sub(H,C)),mag(sub(H,D)));
 float crank=delta(sub(H,C),sub(upper,C));
 #define ARM(q) arc(q,A,boom)
 #define PART(n,p,a) pose(c,N_hyd_##n,ARM(p),X,boom+(a),tick)
 PART(tp_dogbone,dogpin,dog);
 PART(tp_guide,G,delta(sub(F,G),sub(end,G)));
 PART(tp_crank,C,crank);
 PART(tp_link,upper,delta(sub(D,H),sub(dogpin,upper)));
 V tiltEnd=ARM(arc(P_tilt_rod,C,crank));
 float tiltAng=delta(sub(P_tilt_rod,P_tilt_barrel),sub(tiltEnd,P_tilt_barrel));
 pose(c,N_hyd_tilt_barrel,P_tilt_barrel,X,tiltAng,tick);
 pose(c,N_hyd_tilt_rod,tiltEnd,X,tiltAng,tick);
 V centre={0,.75667f,.070868f};
 for(int i=0;i<2;i++){
  V base=i?P_lift_barrel_r:P_lift_barrel_l,rod=i?P_lift_rod_r:P_lift_rod_l;
  V to=ARM(rod);float ang=delta(sub(rod,base),sub(to,base));
  pose(c,i?N_hyd_lift_barrel_r:N_hyd_lift_barrel_l,base,X,ang,tick);
  pose(c,i?N_hyd_lift_rod_r:N_hyd_lift_rod_l,to,X,ang,tick);
  base=i?P_steer_barrel_r:P_steer_barrel_l;rod=i?P_steer_rod_r:P_steer_rod_l;
  to=add(centre,turn(sub(rod,centre),yaw));V v=sub(rod,base),w=sub(to,base);
  ang=atan2f(v.z*w.x-v.x*w.z,v.x*w.x+v.z*w.z);
  pose(c,i?N_hyd_steer_barrel_r:N_hyd_steer_barrel_l,base,Y,ang,tick);
  pose(c,i?N_hyd_steer_rod_r:N_hyd_steer_rod_l,to,Y,ang,tick);
 }
}

static void lamp(TransformColumn*c,int id,int on,unsigned tick){
 T t=tr((V){0},X,0);
 if(!on)t.scale=(V){.00001f,.00001f,.00001f};
 write_transform(c[id],&t,tick);
}
static void draw(TransformColumn*c,const unsigned char*r,int active,unsigned tick,VisualBinding*bind,uint64_t comp){
 #define PUT(n,p,ax,a) pose(c,N_##n,p,ax,a,tick)
 float speed=F(r,0x5b4),rpm=limit(F(r,0x3b0),0,3000);
 T f,b;memcpy(&f,c[N_front].transform,sizeof f);memcpy(&b,c[N_boom].transform,sizeof b);
 float yaw=2*atan2f(f.rotation[1],f.rotation[3]),boom=2*atan2f(b.rotation[0],b.rotation[3]);
 float tip=limit(-F(r,0x5d8)-.58f,-.68f,1.2f)+boom*.45f;
 int source=bucket_pitch(bind,comp,boom,yaw,&tip);
 if(active){
 if(source&&isfinite(tip)){
  InterlockedExchange(&q52pitch,(LONG)lroundf(tip*1000000.f));
  InterlockedExchange(&q52pitchIndex,(LONG)bind->fleet_index);
  InterlockedExchange(&q52pitchAge,(LONG)GetTickCount());
 }
 PUT(cab_wheel,P_cab_wheel,sub(P_cab_wheel_axis,P_cab_wheel),yaw*7+steer*.3f);
 PUT(cab_pedal_throttle,P_cab_pedal_throttle,X,pedal*.35f);
 PUT(cab_pedal_brake,P_cab_pedal_brake,X,brake*.3f);
 PUT(cab_lever_lift,P_cab_lever_lift,X,-lift*.31f);
 PUT(cab_lever_tilt,P_cab_lever_tilt,X,-tilt*.31f);
 PUT(cab_lever_aux,P_cab_lever_aux,X,-aux*.22f);
 T road=gauge(P_cab_needle_speed,1,fabsf(speed)*3.6f/40.f);
 T revcounter=gauge(P_cab_needle_rev,0,rpm/2000.f);
 write_transform(c[N_cab_needle_speed],&road,tick);
 write_transform(c[N_cab_needle_rev],&revcounter,tick);
 float a=(1-cosf(sweep))*.56f;
 PUT(wiper,P_wiper,sub(P_wiper_axis,P_wiper),a);
 V v=sub(P_wiper_blade,P_wiper);
 // The pantograph holds the blade vertical while its pin traces the
 // same inclined circle as the end of the arm.
 PUT(wiper_blade,add(P_wiper,orbit(v,sub(P_wiper_axis,P_wiper),a)),Z,0);
 int sp=(int)roundf(fabsf(speed)*36),rev=(int)roundf(rpm);
 int digits[]={sp/100%10,sp/10%10,sp%10,rev/1000,rev/100%10,rev/10%10,rev%10};
 const int codes[]={63,6,91,79,102,109,125,7,127,111};
 for(int n=0;n<PART_COUNT;n++){
  const char*k=part_names[n];if(strncmp(k,"cab_lcd_",8))continue;
  k+=8;int on=0;
  if(k[0]=='d'&&k[1]>='1'&&k[1]<='7')on=codes[digits[k[1]-'1']]&(1<<(k[2]-'a'));
  else if(!strncmp(k,"dir",3))on=k[3]==(speed>.08?'F':speed<-.08?'R':'N');
  else if(!strncmp(k,"eng",3))on=atoi(k+3)<=roundf(rpm*.006f);
  else if(!strncmp(k,"hyd",3))on=atoi(k+3)<=roundf(fmaxf(fabsf(lift),fabsf(tilt))*12);
  pose(c,n,on?(V){0,0,0}:(V){-.025f,-.015f,.035f},X,0,tick);
 }
 }
 unsigned mode=q52_light_mode(bind->fleet_index,r);
 lamp(c,N_lamp_front,mode>0,tick);
 lamp(c,N_lamp_work,mode>0,tick);
 lamp(c,N_lamp_marker,mode>0,tick);
 lamp(c,N_lamp_tail,mode>0,tick);
 lamp(c,N_lamp_stop,active&&brake>.10f,tick);
 lamp(c,N_lamp_reverse,speed<-.08f,tick);
 lamp(c,N_lamp_beacon,mode==3&&GetTickCount64()%760<190,tick);
 linkages(c,tick,boom,tip-boom,yaw);

}
__declspec(dllexport) void Q52RenderVisuals(const void*ecs,const unsigned char*w,uint64_t comp,unsigned tick,void*unused){
 (void)unused;if(!ecs||!w||!ptr(w+FLEET))return;
 AcquireSRWLockExclusive(&visual_lock);
 for(int j=0;j<BINDING_COUNT;j++){
 VisualBinding*b=&bindings[j];if(b->ecs!=ecs||b->fleet_index>=u64(w+FLEET_COUNT))continue;
 const unsigned char*r=ptr(w+FLEET)+b->fleet_index*FLEET_RECORD_SIZE;
 const uint64_t len=u64(r+16);
 if(r[0x616]!=29 || r[0x604] || u64(r)>>63 || len<27 || len>46 || !ptr(r+8) ||
    memcmp(ptr(r+8),"runtime-spawn-",14) || memcmp(ptr(r+8)+len-12,"-dunfell-q52",12))continue;
 TransformColumn c[PART_COUNT];int i=0;
 for(;i<PART_COUNT;i++){c[i]=transform_at(ecs,b->parts[i],comp);if(!c[i].transform)break;}
 if(i==PART_COUNT)draw(c,r,!w[0x100c]&&u64(w+0x3178)==b->fleet_index,tick,b,comp);
 }
 ReleaseSRWLockExclusive(&visual_lock);
}
