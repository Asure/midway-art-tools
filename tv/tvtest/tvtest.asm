        .title  "tvtest"
        .global START
        .global LOOP
        .text
START:
        movi    12345678h,a0
        movi    0,a1
        movi    0BEEFh,b0
LOOP:
        addk    1,a1
        jruc    LOOP
        .end
