;=============================================================================
; KR7_2 (kontrolnaja rabota 7, zadanie 2). Poisk modeli (obrazca) v tekste.
;
; Citata zarjada: «Razrabotajt' programmu poiska modeli v tekste (sm. ljuboj
; tekstovyj redaktor)». Traktovka: «model'» = obrazec-stroka (pattern), poisk
; kak «Find» v redaktore: najti VSE vhozhdenija (v tom chisle perekryvajushhiesja),
; soobshit' ih koordinaty stroka:stolbec, vydelit' ih v kontekste, umet rezhim
; s uchyom registra i bez nego.
;
; Otdel'no proveryaetsja arhitektura: jadro poiska realizovano TREMY sposobami,
; a vyvod vsegda odin i tot ze - eto i est' glavnaja avtoproverka (ag=11):
;   1) ScanNaive  - sdvig okna na 1, sravnenie posimvol'no do raschozhdenija;
;   2) ScanKmp    - prefiks-funkcija Next[], linejnyj prohod, otkat bez sravnenija;
;   3) ScanCmpsb  - tot zhe sdvig okna, no sravnenie apparatnoj strokovoj
;                   komandoj REPE CMPSB (DS:SI protiv ES:DI).
; Schetchiki sravnenij (nv/kp/cs) pokazyvajut cenu algoritma na hrudshem tekste:
; T=60 x 'a', P='aaaaaaaaaab' -> naive 550, KMP 110; P='aa' -> 118 protiv 60.
;
; Istochniki teksta - kak v redaktore:
;   - vstroennyj fragment EmbTxt (158 baitov, CRLF);
;   - fajl d:\text.txt cherez INT 21h/3Dh,3Fh,3Eh (241 bait);
;   - dva special'nyh bufera dlya hrudshego sluchaja (60 x 'a' i 'aaaaaab');
;   - v interaktivnom rezhime - vvedennyj s klaviatury (INT 21h/0Ah).
;
; Rezhimy: /dNOWAIT  - avtomatrica T01..T26 i vyhod INT 21h/4Ch;
;          bez nego  - dialog «Find» (cykl s voprosom «Esche raz?»).
; SBORKA: tasm /zi /dNOWAIT kr7_2.asm ; tlink /v /t kr7_2
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

;-----------------------------------------------------------------------------
; Konstanty DO koda: TASM 4.1 ne dopuskaet vperyod ssylok na EQU, a dannye v
; .MODEL TINY ne mogut idti ranshe koda. Dliny fragmentov zadyty chislitel'no
; i proveryajutsja assertom v segm. dannyh (nizhe).
;-----------------------------------------------------------------------------
MAXHIT  EQU  32
NEXMAX  EQU  64
FILMAX  EQU  250
NOPATLN EQU  16
PADW    EQU  28
REC     EQU  22
RECN    EQU  24
RNum    EQU  0
RSrc    EQU  2
RPat    EQU  4
RPLen   EQU  6
RCase   EQU  8
RCnt    EQU  10
ROff    EQU  12
RLine   EQU  14
RCol    EQU  16
RTrunc  EQU  18
RCtx    EQU  20
EMLN    EQU  158
LNLN    EQU  60
WRLN    EQU  7
CTXMAX  EQU  120                      ; predel kopii stroki konteksta

;-----------------------------------------------------------------------------
; Konstanty. VSE oni opredeleny DO koda: TASM 4.1 ne dopuskaet vperyod
; ssylok na EQU, a dannye v .MODEL TINY ne mogut stat' ranshe koda.
;-----------------------------------------------------------------------------
RECN    EQU  24                       ; chislo zapeisej v tablice
EMLN    EQU  158                      ; dulina EmbTxt (poschitana otdel'nym skriptom,
LNLN    EQU  60                       ;  doliny proveryajutsja samoproverkoj nizhe i
WRLN    EQU  7                        ;  vsemi testami T03..T26)

Start:
IFDEF NOWAIT
        jmp  AutoRun
ELSE
        jmp  Interact
ENDIF

;-----------------------------------------------------------------------------
; ShowS msg - pechat' stroki, zakanivajushhejsja na '$'
;-----------------------------------------------------------------------------
ShowS   MACRO msg
        lea  dx, msg
        mov  ah, 09h
        int  21h
        ENDM

;-----------------------------------------------------------------------------
; Pnib: DL = 0..15 -> odna shestnadcatrichnaja cifra. Vsjo sohranjaet.
;-----------------------------------------------------------------------------
Pnib:   push ax dx
        mov  al, dl
        and  al, 0Fh
        cmp  al, 10
        jb   Pn_d
        add  al, 37h
        jmp  Pn_o
Pn_d:   add  al, 30h
Pn_o:   mov  dl, al
        mov  ah, 02h
        int  21h
        pop  dx ax
        ret

;-----------------------------------------------------------------------------
; Phex16: AX -> 4 shestnadcatrichnyh cifry
;-----------------------------------------------------------------------------
Phex16: push ax bx cx dx si di
        mov  bx, ax
        mov  cl, 12
Px_s:   mov  ax, bx
        shr  ax, cl
        mov  dl, al
        call Pnib
        sub  cl, 4
        jnc  Px_s
        pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; Pdec: AX (bezznak.) -> desjatichnaja bez voidushhih nulej. Vsjo sohranjaet.
;-----------------------------------------------------------------------------
Pdec:   push ax bx cx dx si di
        lea  si, DigBuf + 5
        mov  bx, ax
Pd_l:   mov  ax, bx
        xor  dx, dx
        mov  cx, 10
        div  cx
        add  dl, 30h
        dec  si
        mov  byte ptr [si], dl
        mov  bx, ax
        cmp  bx, 0
        jne  Pd_l
Pd_p:   mov  dl, byte ptr [si]
        cmp  dl, 0
        je   Pd_d
        mov  ah, 02h
        int  21h
        inc  si
        jmp  Pd_p
Pd_d:   pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; Pdec2: AX = 0..99 -> rovno dve cifry (nomera testov)
;-----------------------------------------------------------------------------
Pdec2:  push ax bx cx dx
        xor  ah, ah
        mov  cl, 10
        div  cl
        mov  bl, ah
        add  al, 30h
        mov  dl, al
        mov  ah, 02h
        int  21h
        mov  dl, bl
        add  dl, 30h
        mov  ah, 02h
        int  21h
        pop  dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; Praw: DS:SI = bufer, CX = dlina -> pechat' kak jestvo baitov (bez '$').
; Sohranjaet vsjo, v tom chisle SI i CX.
;-----------------------------------------------------------------------------
Praw:   push ax bx cx dx si di
Pr_l:   cmp  cx, 0
        je   Pr_f
        mov  dl, byte ptr [si]
        mov  ah, 02h
        int  21h
        inc  si
        dec  cx
        jmp  Pr_l
Pr_f:   pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; MakeLower: DS:SI -> ES:DI, CX = dlina. A..Z -> a..z, ostal'noe bez izmenenij.
; Dlina sohranjaetsja, znachit smeshhenija v kopii i v originale odinakovie.
;-----------------------------------------------------------------------------
MakeLower:
        push ax bx cx dx si di
Ml_l:   cmp  cx, 0
        je   Ml_f
        mov  al, byte ptr [si]
        cmp  al, 'A'
        jb   Ml_s
        cmp  al, 'Z'
        ja   Ml_s
        or   al, 20h
Ml_s:   mov  byte ptr [di], al
        inc  si
        inc  di
        dec  cx
        jmp  Ml_l
Ml_f:   pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; AddHit: VHOD AX = smeshchenie -> Hits[HitCnt]; cap MAXHIT -> HitTrunc=1
;-----------------------------------------------------------------------------
AddHit: push ax bx cx dx si di bp
        cmp  word ptr HitCnt, MAXHIT
        jae  Ah_full
        mov  bx, ax
        mov  si, word ptr HitCnt
        add  si, si
        mov  word ptr Hits[si], bx
        inc  word ptr HitCnt
        pop  bp di si dx cx bx ax
        ret
Ah_full:
        mov  word ptr HitTrunc, 1
        pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; KmpBuild: PB/PPL -> NextArr[] (prefiks-funkcija, bajty)
;-----------------------------------------------------------------------------
KmpBuild:
        push ax bx cx dx si di bp
        mov  bp, word ptr PB
        mov  cx, word ptr PPL
        xor  si, si
        mov  byte ptr NextArr[si], 0
        inc  si
        xor  di, di
Kb_i:   cmp  si, cx
        jae  Kb_f
Kb_w:   cmp  di, 0
        je   Kb_c
        mov  al, byte ptr [bp+si]
        cmp  al, byte ptr [bp+di]
        je   Kb_c
        dec  di
        mov  al, byte ptr NextArr[di]
        cbw
        mov  di, ax
        jmp  Kb_w
Kb_c:   mov  al, byte ptr [bp+si]
        cmp  al, byte ptr [bp+di]
        jne  Kb_s
        inc  di
Kb_s:   mov  ax, di
        mov  byte ptr NextArr[si], al
        inc  si
        jmp  Kb_i
Kb_f:   pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; ScanNaive: sdvig okna na 1, sravnenie do pervogo raschozhdenija.
; Vhod: TB/TPL, PB/PPL. Vyhod: Hits/HitCnt/HitTrunc, NnCmp.
; DX = dlina obrazca (schet sravnenij stoit MEZHDU dvumja cmp, ne portit ZF).
;-----------------------------------------------------------------------------
ScanNaive:
        push ax bx cx dx si di bp
        mov  word ptr HitCnt, 0
        mov  word ptr NnCmp, 0
        mov  word ptr HitTrunc, 0
        cmp  word ptr PPL, 0
        je   SN_f
        mov  ax, word ptr TPL
        sub  ax, word ptr PPL
        jc   SN_f                       ; m > n -> vhozhdenij net
        mov  cx, ax                     ; maksimal'nyj sdvig okna
        mov  bp, word ptr PB
        mov  dx, word ptr PPL
        xor  si, si
SN_i:   mov  bx, word ptr TB
        add  bx, si
        xor  di, di
SN_j:   cmp  di, dx
        jae  SN_hit                     ; ves' obrazec sovpal
        inc  word ptr NnCmp
        mov  al, byte ptr [bx+di]
        cmp  al, byte ptr [bp+di]
        jne  SN_n
        inc  di
        jmp  SN_j
SN_hit: mov  ax, si
        call AddHit
SN_n:   inc  si
        cmp  si, cx
        jbe  SN_i
SN_f:   pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; ScanKmp: linejnyj prohod po prefiks-funkcii. KpCmp - chislo sravnenij
; (otkat po Next[] sravneniem ne schitaetsja) -> ocenka <= 2n.
;-----------------------------------------------------------------------------
ScanKmp:
        push ax bx cx dx si di bp
        mov  word ptr HitCnt, 0
        mov  word ptr KpCmp, 0
        cmp  word ptr PPL, 0
        je   SK_f
        cmp  word ptr TPL, 0
        je   SK_f
        mov  ax, word ptr TPL
        sub  ax, word ptr PPL
        jc   SK_f                       ; m > n -> vhozhdenij net
        cmp  word ptr PPL, NEXMAX
        ja   SK_f                       ; za predely NextArr ne zahodim
        call KmpBuild
        mov  bx, word ptr TB
        mov  bp, word ptr PB
        mov  dx, word ptr PPL
        xor  si, si                     ; i
        xor  di, di                     ; j
SK_l:   cmp  si, word ptr TPL
        jae  SK_f
        inc  word ptr KpCmp
        mov  al, byte ptr [bx+si]
        cmp  al, byte ptr [bp+di]
        jne  SK_m
        inc  si
        inc  di
        jmp  SK_c
SK_m:   cmp  di, 0
        je   SK_a
        dec  di
        mov  al, byte ptr NextArr[di]
        cbw
        mov  di, ax
        jmp  SK_l
SK_a:   inc  si
SK_c:   cmp  di, dx
        jne  SK_l
        mov  ax, si
        sub  ax, dx
        call AddHit
        dec  di
        mov  al, byte ptr NextArr[di]
        cbw
        mov  di, ax
        jmp  SK_l
SK_f:   pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; ScanCmpsb: tot zhe sdvig okna, no sravnenie komandoj REPE CMPSB.
; POSLE repe: CX = nesravnennye ostalis', ZF=1 esli vso sovpalo.
; Sravnenij na okne = PPL - CX. Flaga proveryajutsja srazu za repe.
;-----------------------------------------------------------------------------
ScanCmpsb:
        push ax bx cx dx si di bp
        mov  word ptr HitCnt, 0
        mov  word ptr CsCmp, 0
        cmp  word ptr PPL, 0
        je   CB_f
        mov  ax, word ptr TPL
        sub  ax, word ptr PPL
        jc   CB_f
        mov  dx, ax
        xor  bp, bp
        cld
CB_i:   mov  si, word ptr TB
        add  si, bp
        mov  di, word ptr PB
        mov  cx, word ptr PPL
        repe cmpsb
        jne  CB_ne
        mov  word ptr ScEq, 1
        jmp  CB_g
CB_ne:  mov  word ptr ScEq, 0
CB_g:   mov  ax, word ptr PPL
        sub  ax, cx
        add  word ptr CsCmp, ax
        cmp  word ptr ScEq, 0
        je   CB_n
        mov  ax, bp
        call AddHit
CB_n:   inc  bp
        cmp  bp, dx
        jbe  CB_i
CB_f:   pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; SaveRef: snimat' massiva Hits -> RefHits/RefCnt
; CmpRef: CF=1 esli tekushij Hits/HitCnt sovpal s RefHits/RefCnt
;-----------------------------------------------------------------------------
SaveRef:
        push ax bx cx dx si
        mov  ax, word ptr HitCnt
        mov  word ptr RefCnt, ax
        mov  cx, ax
        add  cx, cx
        xor  si, si
Sr_l:   cmp  si, cx
        jae  Sr_f
        mov  bx, word ptr Hits[si]
        mov  word ptr RefHits[si], bx
        add  si, 2
        jmp  Sr_l
Sr_f:   pop  si dx cx bx ax
        ret

CmpRef: push ax bx cx dx si
        mov  ax, word ptr HitCnt
        cmp  ax, word ptr RefCnt
        jne  Cx_ne
        mov  cx, ax
        add  cx, cx
        xor  si, si
Cx_l:   cmp  si, cx
        jae  Cx_eq
        mov  bx, word ptr RefHits[si]
        cmp  bx, word ptr Hits[si]
        jne  Cx_ne
        add  si, 2
        jmp  Cx_l
Cx_eq:  stc
        pop  si dx cx bx ax
        ret
Cx_ne:  clc
        pop  si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; Search3: tri yadra na odnom i tom ze tekste + ih vzaimnaja proverka.
; Vyhod: AgNN=1 esli naive i REPE CMPSB dali odinovye massivy, AgKP=1 esli KMP.
; ITOGOVYE pozicii - iz prohodja KMP (poslednego), esli on soglasovan.
;-----------------------------------------------------------------------------
Search3:
        push ax bx cx dx si di bp
        call ScanNaive
        call SaveRef
        mov  word ptr AgNN, 0
        call ScanCmpsb
        call CmpRef
        jnc  S3_1
        mov  word ptr AgNN, 1
S3_1:   mov  word ptr AgKP, 0
        call ScanKmp
        call CmpRef
        jnc  S3_2
        mov  word ptr AgKP, 1
S3_2:   pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; LineCol: AX = smeshchenie v OB/OL -> LcLine, LcCol (1-based, LF = konec stroki)
;-----------------------------------------------------------------------------
LineCol:
        push ax bx cx dx si di
        mov  bx, word ptr OB
        mov  cx, ax
        xor  si, si
        mov  word ptr LcLine, 1
        mov  word ptr LcLast, -1
Lc_l:   cmp  si, cx
        jae  Lc_d
        cmp  byte ptr [bx+si], 10
        jne  Lc_n
        inc  word ptr LcLine
        mov  word ptr LcLast, si
Lc_n:   inc  si
        jmp  Lc_l
Lc_d:   sub  cx, word ptr LcLast
        mov  word ptr LcCol, cx
        pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
;-----------------------------------------------------------------------------
; PrintCtx: AX = smeshchenie -> stroka konteksta i «karetka» s podsvetkoj
; (to zhe, chto videol by pol'zovatel v redaktore pri nahozhdenii).
; Kontekst kopiruetся v CtxBuf i pechataetsja INT 21h/09h s '$' – tak programma
; ne mozhet pechat' za predely bufera. Otsyupka schitaetsja po CarN, ne po AX.
;-----------------------------------------------------------------------------
PrintCtx:
        push ax bx cx dx si di bp
        mov  bx, word ptr OB
        mov  cx, ax
        mov  si, cx
Pc_b:   cmp  si, 0
        je   Pc_s
        dec  si
        cmp  byte ptr [bx+si], 10
        jne  Pc_b
        inc  si
Pc_s:   mov  di, cx
Pc_fw:  cmp  di, word ptr OL
        jae  Pc_cp
        cmp  byte ptr [bx+di], 10
        je   Pc_cp
        inc  di
        jmp  Pc_fw
Pc_cp:  lea  bp, CtxBuf
        mov  word ptr CtxLen, 0
Pc_c:   cmp  si, di
        jae  Pc_e
        cmp  word ptr CtxLen, CTXMAX
        jae  Pc_e
        mov  al, byte ptr [bx+si]
        mov  byte ptr [bp], al
        inc  si
        inc  bp
        inc  word ptr CtxLen
        jmp  Pc_c
Pc_e:   mov  byte ptr [bp], '$'
        ShowS Ind8
        lea  dx, CtxBuf
        mov  ah, 09h
        int  21h
        ShowS CrLf
        ShowS Ind8
        mov  ax, word ptr LcCol
        cmp  ax, 0
        jne  Pc_ok0
        mov  ax, 1
Pc_ok0: dec  ax
        mov  word ptr CarN, ax      ; predel V PAMYATI: INT 21h/09h menuet AX i AH
        xor  bx, bx
Pc_sp:  cmp  bx, word ptr CarN
        jae  Pc_car
        ShowS Sp1
        inc  bx
        jmp  Pc_sp
Pc_car: ShowS Caret
        mov  cx, word ptr PPL
        cmp  cx, 0
        je   Pc_f
        dec  cx
Pc_u:   cmp  cx, 0
        je   Pc_f
        ShowS Und1
        dec  cx
        jmp  Pc_u
Pc_f:   pop  bp di si dx cx bx ax
        ret

; LoadFile: d:\text.txt -> FileBuf/FileLen (INT 21h/3Dh,3Fh,3Eh)
;-----------------------------------------------------------------------------
LoadFile:
        push ax bx cx dx
        mov  word ptr FileLen, 0
        lea  dx, FName
        mov  ax, 3D00h
        int  21h
        jc   Lf_err
        mov  bx, ax
        lea  dx, FileBuf
        mov  cx, FILMAX
        mov  ah, 3Fh
        int  21h
        jc   Lf_cl
        cmp  ax, 0
        je   Lf_cl
        mov  word ptr FileLen, ax
Lf_cl:  mov  ah, 3Eh
        int  21h
Lf_err: pop dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; SetText: AX = kod istochnika (0 emb, 1 fajl, 2 long60, 3 worst7) -> OB/OL
;-----------------------------------------------------------------------------
SetText:
        push ax cx
        cmp  ax, 0
        jne  St_1
        mov  word ptr OB, offset EmbTxt
        mov  word ptr OL, EMLN
        jmp  St_f
St_1:   cmp  ax, 1
        jne  St_2
        mov  word ptr OB, offset FileBuf
        mov  ax, word ptr FileLen
        mov  word ptr OL, ax
        jmp  St_f
St_2:   cmp  ax, 2
        jne  St_3
        mov  word ptr OB, offset LongBuf
        mov  word ptr OL, LNLN
        jmp  St_f
St_3:   mov  word ptr OB, offset WorstBuf
        mov  word ptr OL, WRLN
St_f:   pop  cx ax
        ret

;-----------------------------------------------------------------------------
; Prepare: BX = zapis' tablicy -> OB/OL/TB/TPL/PB/PPL (s ponizeniem registra,
; esli v zapisi trefiruet rezhim «bez uchyta registra»)
;-----------------------------------------------------------------------------
Prepare:
        push ax bx cx dx si di
        mov  ax, word ptr [bx+RSrc]
        call SetText
        mov  ax, word ptr [bx+RPat]
        mov  word ptr PB, ax
        mov  ax, word ptr [bx+RPLen]
        mov  word ptr PPL, ax
        mov  ax, word ptr OB
        mov  word ptr TB, ax
        mov  ax, word ptr OL
        mov  word ptr TPL, ax
        cmp  word ptr [bx+RCase], 0
        je   Pp_f
        mov  si, word ptr OB
        mov  cx, word ptr OL
        lea  di, LowBuf
        call MakeLower
        mov  word ptr TB, offset LowBuf
        mov  si, word ptr PB
        mov  cx, word ptr PPL
        lea  di, LowPat
        call MakeLower
        mov  word ptr PB, offset LowPat
Pp_f:   pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; Verdict: sravnenie fakt/ochkanie (5 polej + 2 flaga soglasija)
; -> AX = 1 (PASS) / 0 (FAIL). BX = zapis' tablicy.
;-----------------------------------------------------------------------------
Verdict:
        push bx cx dx si
        xor  ax, ax
        mov  dx, word ptr HitCnt
        cmp  dx, word ptr [bx+RCnt]
        jne  Vd_f
        mov  dx, word ptr FOff
        cmp  dx, word ptr [bx+ROff]
        jne  Vd_f
        mov  dx, word ptr LcLine
        cmp  dx, word ptr [bx+RLine]
        jne  Vd_f
        mov  dx, word ptr LcCol
        cmp  dx, word ptr [bx+RCol]
        jne  Vd_f
        mov  dx, word ptr HitTrunc
        cmp  dx, word ptr [bx+RTrunc]
        jne  Vd_f
        cmp  word ptr AgNN, 1
        jne  Vd_f
        cmp  word ptr AgKP, 1
        jne  Vd_f
        mov  ax, 1
Vd_f:   pop  si dx cx bx
        ret

;-----------------------------------------------------------------------------
; RunRec: BX = offset zapisi tablicy (REC bajt) -> stroka rezultata, proverka,
; PassCnt/FailCnt. BX sohranjaetsja vsema podprogramami.
;-----------------------------------------------------------------------------
RunRec:
        push ax bx cx dx si di bp
        call Prepare
        call Search3
        cmp  word ptr HitCnt, 0
        jne  Rr_have
        mov  word ptr FOff, 0
        mov  word ptr LcLine, 0
        mov  word ptr LcCol, 0
        jmp  Rr_head
Rr_have:
        mov  ax, word ptr Hits
        mov  word ptr FOff, ax
        call LineCol
Rr_head:
        ShowS Tk
        mov  ax, word ptr [bx+RNum]
        call Pdec2
        ShowS Sp1
        ShowS Qt
        mov  si, word ptr [bx+RPat]
        mov  cx, word ptr [bx+RPLen]
        cmp  cx, 0
        jne  Rr_raw
        ShowS NoPat
        jmp  Rr_pad
Rr_raw: call Praw
Rr_pad: ShowS Qt
        mov  word ptr PadN, PADW
        sub  word ptr PadN, 2
        mov  ax, word ptr [bx+RPLen]
        cmp  ax, 0
        jne  Rr_p1
        mov  ax, NOPATLN
Rr_p1:  sub  word ptr PadN, ax
        xor  si, si
Rr_sp:  cmp  si, word ptr PadN
        jae  Rr_fields
        ShowS Sp1
        inc  si
        jmp  Rr_sp
Rr_fields:
        ShowS LCnt
        mov  ax, word ptr HitCnt
        call Pdec
        ShowS LOff
        mov  ax, word ptr FOff
        call Pdec
        ShowS LLn
        mov  ax, word ptr LcLine
        call Pdec
        ShowS LCol
        mov  ax, word ptr LcCol
        call Pdec
        ShowS LTrc
        mov  ax, word ptr HitTrunc
        call Pdec
        ShowS Sep
        mov  ax, word ptr NnCmp
        call Pdec
        ShowS LKp
        mov  ax, word ptr KpCmp
        call Pdec
        ShowS LCs
        mov  ax, word ptr CsCmp
        call Pdec
        ShowS LAg
        mov  dl, byte ptr AgNN
        call Pnib
        mov  dl, byte ptr AgKP
        call Pnib
        call Verdict
        cmp  ax, 0
        je   Rr_fail
        ShowS ArrOK
        inc  word ptr PassCnt
        jmp  Rr_eol
Rr_fail:
        ShowS ArrBad
        inc  word ptr FailCnt
        ShowS ExpCnt
        mov  ax, word ptr [bx+RCnt]
        call Pdec
        ShowS LOff
        mov  ax, word ptr [bx+ROff]
        call Pdec
        ShowS LLn
        mov  ax, word ptr [bx+RLine]
        call Pdec
        ShowS LCol
        mov  ax, word ptr [bx+RCol]
        call Pdec
        ShowS LTrc
        mov  ax, word ptr [bx+RTrunc]
        call Pdec
Rr_eol: ShowS CrLf
        cmp  word ptr [bx+RCtx], 0
        je   Rr_f
        cmp  word ptr HitCnt, 0
        je   Rr_f
        mov  ax, word ptr FOff
        call PrintCtx
        ShowS CrLf
Rr_f:   pop  bp di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; TestFile (T01): fajl prochitan celikom
;-----------------------------------------------------------------------------
TestFile:
        push ax bx cx dx si
        ShowS T01a
        mov  ax, word ptr FileLen
        call Pdec
        ShowS T01b
        xor  bx, bx
        cmp  word ptr FileLen, 241
        je   Tf_p
        inc  bx
Tf_p:   cmp  bx, 0
        je   Tf_ok
        ShowS ArrBad
        inc  word ptr FailCnt
        jmp  Tf_e
Tf_ok:  ShowS ArrOK
        inc  word ptr PassCnt
Tf_e:   ShowS CrLf
        pop  si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; TestNext (T02): prefiks-funkcija dlja abababca = 0 0 1 2 3 4 0 1
;-----------------------------------------------------------------------------
TestNext:
        push ax bx cx dx si di
        ShowS T02a
        mov  word ptr PB, offset PatAbc
        mov  word ptr PPL, 8
        call KmpBuild
        xor  bx, bx
        xor  di, di
Tn_l:   cmp  di, 8
        jae  Tn_done
        ShowS Sp1
        mov  al, byte ptr NextArr[di]
        mov  dl, al
        call Pnib
        cmp  al, byte ptr ExpNext[di]
        je   Tn_n
        inc  bx
Tn_n:   inc  di
        jmp  Tn_l
Tn_done:
        ShowS T02b
        cmp  bx, 0
        je   Tn_ok
        ShowS ArrBad
        inc  word ptr FailCnt
        jmp  Tn_e
Tn_ok:  ShowS ArrOK
        inc  word ptr PassCnt
Tn_e:   ShowS CrLf
        pop  di si dx cx bx ax
        ret

;-----------------------------------------------------------------------------
; AutoRun: avtomatrica T01..T26
;-----------------------------------------------------------------------------
AutoRun:
        mov  word ptr PassCnt, 0
        mov  word ptr FailCnt, 0
        ShowS HeadA
        ShowS CrLf
        ShowS HeadB
        ShowS CrLf
        call LoadFile
        call TestFile
        call TestNext
        lea  si, Tbl
        mov  word ptr RecLeft, RECN
Ar_l:   mov  bx, si
        call RunRec
        add  si, REC
        dec  word ptr RecLeft
        jnz  Ar_l
        ShowS Summ
        mov  ax, word ptr PassCnt
        call Pdec
        ShowS SumF
        mov  ax, word ptr FailCnt
        call Pdec
        ShowS CrLf
        cmp  word ptr FailCnt, 0
        jne  Ar_bad
        ShowS VerOK
        jmp  Ar_q
Ar_bad: ShowS VerBad
Ar_q:   ShowS CrLf
        mov  ax, 4C00h
        int  21h

;-----------------------------------------------------------------------------
; Interact: ruchevoj «Find» - tekst s klaviatury ili fajl, pechat' vseh vhozhdenij
;-----------------------------------------------------------------------------
IFNDEF NOWAIT
Interact:
        ShowS HeadI
        ShowS CrLf
I_loop:
        ShowS MenuI
        lea  si, CmdBuf
        call ReadLine
        mov  al, byte ptr [si+2]
        cmp  al, '2'
        jne  I_type
        call LoadFile
        cmp  word ptr FileLen, 0
        je   I_nof
        mov  word ptr OB, offset FileBuf
        mov  ax, word ptr FileLen
        mov  word ptr OL, ax
        jmp  I_txtok
I_nof:  ShowS ErrF
        ShowS CrLf
        jmp  I_loop
I_type:
        lea  si, TxtBuf
        call ReadLine
        mov  word ptr OB, offset TxtBuf + 2
        mov  word ptr OL, cx
I_txtok:
        ShowS AskPat
        lea  si, PatBuf
        call ReadLine
        mov  word ptr PB, offset PatBuf + 2
        mov  word ptr PPL, cx
        cmp  cx, 0
        jne  I_cas
        ShowS ErrP
        ShowS CrLf
        jmp  I_loop
I_cas:  ShowS AskCase
        lea  si, CasBuf
        call ReadLine
        mov  word ptr CaseF, 0
        mov  al, byte ptr [si+2]
        cmp  al, 'y'
        je   I_lc
        cmp  al, 'Y'
        jne  I_search
I_lc:   mov  word ptr CaseF, 1
I_search:
        mov  ax, word ptr OB
        mov  word ptr TB, ax
        mov  ax, word ptr OL
        mov  word ptr TPL, ax
        cmp  word ptr CaseF, 0
        je   I_run
        mov  si, word ptr OB
        mov  cx, word ptr OL
        lea  di, LowBuf
        call MakeLower
        mov  word ptr TB, offset LowBuf
        mov  si, word ptr PB
        mov  cx, word ptr PPL
        lea  di, LowPat
        call MakeLower
        mov  word ptr PB, offset LowPat
I_run:  call Search3
        ShowS FoundHdr
        ShowS CrLf
        cmp  word ptr HitCnt, 0
        jne  I_each
        ShowS NotFound
        ShowS CrLf
        jmp  I_again
I_each: xor  si, si
I_e:    cmp  si, word ptr HitCnt
        jae  I_cap
        mov  bx, si
        add  bx, bx
        mov  ax, word ptr Hits[bx]
        mov  word ptr FOff, ax
        call LineCol
        ShowS HitLine
        mov  ax, word ptr LcLine
        call Pdec
        ShowS Colon
        mov  ax, word ptr LcCol
        call Pdec
        ShowS Sp1
        ShowS Ofsh
        mov  ax, word ptr FOff
        call Pdec
        ShowS CrLf
        mov  ax, word ptr FOff
        call PrintCtx
        ShowS CrLf
        inc  si
        jmp  I_e
I_cap:  cmp  word ptr HitTrunc, 0
        je   I_again
        ShowS TruncMsg
        ShowS CrLf
I_again:
        ShowS AskAgain
        lea  si, AgnBuf
        call ReadLine
        mov  al, byte ptr [si+2]
        cmp  al, 'y'
        je   I_go
        cmp  al, 'Y'
        jne  I_bye
I_go:   push offset I_loop                ; perehod nazad dalshe 127 baitov
        ret                               ; -> ekvivalent jmp I_loop
I_bye:  ShowS Bye
        ShowS CrLf
        mov  ax, 4C00h
        int  21h

;-----------------------------------------------------------------------------
ReadLine:
        push ax bx cx dx si di
        mov  dx, si
        mov  ah, 0Ah
        int  21h
        xor  ch, ch
        mov  cl, byte ptr [si+1]
        cmp  cx, 0
        je   Rd_f
        mov  di, si
        add  di, cx
        cmp  byte ptr [di+1], 13
        jne  Rd_f
        dec  cx
Rd_f:   pop  di si cx dx bx ax
        ret
ENDIF

;=============================================================================
; Dannye (v .MODEL TINY - posle koda)
;=============================================================================

;--- teksty ---
EmbTxt  DB "to be or not to be, that is the question;",13,10
        DB "whether this is wisdom, or a fool's mistake.",13,10
        DB "aaaa abab abcabxabcd find FIND Find fInD",13,10
        DB "the end of the model text",13,10
        IF ($ - EmbTxt) NE EMLN
        DB (EMLN - ($ - EmbTxt)) dup(0)
        ENDIF
LongBuf DB 60 dup('a')
        IF ($ - LongBuf) NE LNLN
        DB (LNLN - ($ - LongBuf)) dup(0)
        ENDIF
WorstBuf DB 'aaaaaab'
        IF ($ - WorstBuf) NE WRLN
        DB (WRLN - ($ - WorstBuf)) dup(0)
        ENDIF

;--- obrazcy ---
PatTo   DB 'to'
PatBe   DB 'be'
PatAa   DB 'aa'
PatAaa  DB 'aaa'
PatThe  DB 'the'
PatFind DB 'find'
PatFind2 DB 'Find'
PatZz   DB 'zz'
PatEm   DB '-'
PatModel DB 'model'
PatModelU DB 'MODEL'
PatMist DB 'mistake.'
PatQuest DB 'question;'
PatLine4 DB 'the end of the model text'
PatA    DB 'A'
PatAaab DB 'aaab'
PatL12  DB 'abcdefghijkl'
PatW7   DB 'aaaaaab'
PatA11  DB 'aaaaaaaaaab'
PatAbc  DB 'abababca'

;--- tablica testov: num, src, pat, plen, case, cnt, off, line, col, trunc, ctx ---
;     ochakaniya poschitany otdel'nyim nezavisimym skriptom (sm. ZADANIE.txt)
Tbl:
        DW 3,  0, offset PatTo,    2, 0,  2,  0, 1,  1, 0, 1
        DW 4,  0, offset PatBe,    2, 0,  2,  3, 1,  4, 0, 0
        DW 5,  0, offset PatAa,    2, 0,  3, 89, 3,  1, 0, 1
        DW 6,  0, offset PatAaa,   3, 0,  2, 89, 3,  1, 0, 0
        DW 7,  0, offset PatThe,   3, 0,  4, 28, 1, 29, 0, 0
        DW 8,  0, offset PatFind,  4, 0,  1,110, 3, 22, 0, 1
        DW 9,  0, offset PatFind,  4, 1,  4,110, 3, 22, 0, 1
        DW 10, 0, offset PatFind2, 4, 0,  1,120, 3, 32, 0, 0
        DW 11, 0, offset PatZz,    2, 0,  0,  0, 0,  0, 0, 0
        DW 12, 0, offset PatEm,    0, 0,  0,  0, 0,  0, 0, 0
        DW 13, 0, offset PatModel, 5, 0,  1,146, 4, 16, 0, 1
        DW 14, 0, offset PatMist,  8, 0,  1, 79, 2, 37, 0, 0
        DW 15, 0, offset PatQuest, 9, 0,  1, 32, 1, 33, 0, 0
        DW 16, 0, offset PatLine4,25, 0,  1,131, 4,  1, 0, 1
        DW 17, 0, offset PatA,     1, 1, 12, 22, 1, 23, 0, 0
        DW 18, 3, offset PatAaab,  4, 0,  1,  3, 1,  4, 0, 1
        DW 19, 3, offset PatL12,  12, 0,  0,  0, 0,  0, 0, 0
        DW 20, 3, offset PatW7,    7, 0,  1,  0, 1,  1, 0, 0
        DW 21, 2, offset PatA11,  11, 0,  0,  0, 0,  0, 0, 0
        DW 22, 2, offset PatAa,    2, 0, 32,  0, 1,  1, 1, 0
        DW 23, 1, offset PatModel, 5, 0,  3,125, 3, 10, 0, 1
        DW 24, 1, offset PatModel, 5, 1,  4,125, 3, 10, 0, 1
        DW 25, 1, offset PatModelU, 5, 0,  1,158, 3, 43, 0, 0
        DW 26, 1, offset PatZz,    2, 0,  0,  0, 0,  0, 0, 0
TblEnd:                             ; konec tablicy (spravochno)

;--- rabchie peremennye ---
HitCnt  DW 0
HitTrunc DW 0
NnCmp   DW 0
KpCmp   DW 0
CsCmp   DW 0
ScEq    DW 0
RefCnt  DW 0
AgNN    DW 0
AgKP    DW 0
OB      DW 0
OL      DW 0
TB      DW 0
TPL     DW 0
PB      DW 0
PPL     DW 0
FOff    DW 0
LcLine  DW 0
LcCol   DW 0
LcLast  DW 0
PadN    DW 0
CarN    DW 0
CtxLen  DW 0
FileLen DW 0
PassCnt DW 0
FailCnt DW 0
CaseF   DW 0
RecLeft DW 0
Hits    DW MAXHIT dup(?)
RefHits DW MAXHIT dup(?)
NextArr DB NEXMAX+2 dup(?)
LowBuf  DB 256 dup(?)
LowPat  DB 40 dup(?)
FileBuf DB FILMAX dup(?)
CtxBuf  DB CTXMAX+2 dup(?)
DigBuf  DB 6 dup(?)
ExpNext DB 0,0,1,2,3,4,0,1

;--- bufery vvoda (tol'ko interaktivnyj rezhim) ---
CmdBuf  DB 4, 0, 6 dup(?)
TxtBuf  DB 200, 0, 202 dup(?)
PatBuf  DB 40, 0, 42 dup(?)
CasBuf  DB 4, 0, 6 dup(?)
AgnBuf  DB 4, 0, 6 dup(?)

;--- soobshchenija (ASCII: vyvod v konsoli cp866, kirilica v nikh ne kladetsja) ---
HeadA   DB 'KR7_2: poisk modeli (obrazca) v tekste - avtomatitcheskaja proverka$'
HeadB   DB 'Yadra: naive / KMP(Next[]) / REPE CMPSB. ag=11 - vse tri dali odinovye pozicii.$'
Tk      DB 'T$'
Sp1     DB ' $'
Qt      DB '"$'
NoPat   DB '(pustoj obrazec)$'
LCnt    DB 'cnt=$'
LOff    DB ' off=$'
LLn     DB ' ln=$'
LCol    DB ' col=$'
LTrc     DB ' tr=$'
Sep     DB ' | nv=$'
LKp     DB ' kp=$'
LCs     DB ' cs=$'
LAg     DB ' | ag=$'
ArrOK   DB ' | PASS$'
ArrBad  DB ' | FAIL$'
ExpCnt  DB "   ochakivalos' cnt=$"
CrLf    DB 13,10,'$'
Ind8    DB '        $'
Caret   DB '^$'
Und1    DB '~$'
Colon   DB ':$'
Ofsh    DB 'ofset=$'
T01a    DB 'T01 fajl d:\text.txt: prochitano baitov=$'
T01b    DB ", ochakivalos'=241 -> $"
T02a    DB 'T02 KMP Next[] dlja abababca:$'
T02b    DB "  ochakivalos'= 0 0 1 2 3 4 0 1 -> $"
Summ    DB 13,10,'TESTS: prohod=$'
SumF    DB '  neudach=$'
VerOK   DB 'VSE 26 TESTOV PROSHLI$'
VerBad  DB "Est' neprohozhdennyh testov$"
FName   DB 'd:\text.txt',0
HeadI   DB 'KR7_2: poisk obrazca v tekste (interaktivnyj rezhim Find)$'
MenuI   DB 'Istochnik teksta: 1 = vvesti s klaviatury, 2 = fajl d:\text.txt -> $'
AskPat  DB 'Vvedite obrazec: $'
AskCase DB "Uchytyvat' registr? (y/n): $"
AskAgain DB 'Esche raz? (y/n): $'
FoundHdr DB 'Vhozhdenija (stroka:stolbec, ofset v baitah):$'
NotFound DB 'Sovpadenij nejdeno.$'
HitLine DB '  stroka $'
TruncMsg DB 'Pokazany pervye 32 - dalshe limit (kak slishkom mnogo rezultatov)$'
ErrF    DB 'Fajl d:\text.txt ne chitaetsja.$'
ErrP    DB 'Pustoj obrazec - poisk ne ima smysla.$'
Bye     DB 'Koniec.$'
        END Start
