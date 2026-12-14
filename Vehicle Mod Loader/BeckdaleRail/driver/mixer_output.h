static DWORD WINAPI play(void *unused) {
    (void)unused;
    WAVEFORMATEX format={WAVE_FORMAT_PCM,1,RATE,RATE*2,2,16,0};
    HANDLE ready=CreateEventW(NULL,FALSE,FALSE,NULL);
    if(!ready) return 1;
    static int16_t buffers[BUFFERS][SAMPLES];
    static WAVEHDR headers[BUFFERS];
    for(;;) {
        refresh_settings();
        UINT output=requested_device;
        HWAVEOUT device=NULL;
        if(waveOutOpen(&device,output,&format,(DWORD_PTR)ready,0,CALLBACK_EVENT)!=MMSYSERR_NOERROR) {
            InterlockedExchange(&device_ready,0);
            WaitForSingleObject(ready,500);
            continue;
        }
        memset(headers,0,sizeof(headers));
        unsigned prepared=0;
        int failed=0;
        for(unsigned i=0;i<BUFFERS;++i) {
            headers[i].lpData=(char *)buffers[i];
            headers[i].dwBufferLength=sizeof(buffers[i]);
            train_render(buffers[i],SAMPLES);
            if(waveOutPrepareHeader(device,&headers[i],sizeof(headers[i]))!=MMSYSERR_NOERROR) {
                failed=1;
                break;
            }
            ++prepared;
            if(waveOutWrite(device,&headers[i],sizeof(headers[i]))!=MMSYSERR_NOERROR) {
                failed=1;
                break;
            }
        }
        if(!failed) {
            InterlockedExchange(&device_ready,1);
            for(;;) {
                if(WaitForSingleObject(ready,100)==WAIT_FAILED) break;
                refresh_settings();
                if(output!=requested_device) break;
                for(unsigned i=0;i<BUFFERS;++i)
                    if(headers[i].dwFlags&WHDR_DONE) {
                        train_render(buffers[i],SAMPLES);
                        if(waveOutWrite(device,&headers[i],sizeof(headers[i]))!=MMSYSERR_NOERROR) {
                            failed=1;
                            break;
                        }
                    }
                if(failed) break;
            }
        }
        InterlockedExchange(&device_ready,0);
        waveOutReset(device);
        for(unsigned i=0;i<prepared;++i)
            waveOutUnprepareHeader(device,&headers[i],sizeof(headers[i]));
        waveOutClose(device);
        if(output==requested_device) WaitForSingleObject(ready,500);
    }
}

