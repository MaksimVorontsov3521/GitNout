.286
.MODEL TINY
.CODE
ORG 100h

MAXHIT  EQU  32
NEXMAX  EQU  64
FILMAX  EQU  250
CTXMAX  EQU  120                      

Start:
jmp  Interact

ShowS   MACRO msg
        lea  dx, msg
        mov  ah, 09h
        int  21h
        ENDM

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

ScanNaive:
        push ax bx cx dx si di bp
        mov  word ptr HitCnt, 0
        mov  word ptr NnCmp, 0
        mov  word ptr HitTrunc, 0
        cmp  word ptr PPL, 0
        je   SN_f
        mov  ax, word ptr TPL
        sub  ax, word ptr PPL
        jc   SN_f                       
        mov  cx, ax                     
        mov  bp, word ptr PB
        mov  dx, word ptr PPL
        xor  si, si
SN_i:   mov  bx, word ptr TB
        add  bx, si
        xor  di, di
SN_j:   cmp  di, dx
        jae  SN_hit                     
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
        jc   SK_f                       
        cmp  word ptr PPL, NEXMAX
        ja   SK_f                       
        call KmpBuild
        mov  bx, word ptr TB
        mov  bp, word ptr PB
        mov  dx, word ptr PPL
        xor  si, si                     
        xor  di, di                     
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
        mov  word ptr CarN, ax      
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

Interact:
        ShowS HeadI
        ShowS CrLf
I_loop:
        ShowS MenuI
        lea  si, CmdBuf
        call ReadLine
        ShowS CrLf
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
        ShowS AskTxt
        lea  si, TxtBuf
        call ReadLine
        ShowS CrLf
        mov  word ptr OB, offset TxtBuf + 2
        mov  word ptr OL, cx
I_txtok:
        ShowS AskPat
        lea  si, PatBuf
        call ReadLine
        ShowS CrLf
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
        ShowS CrLf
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
        ShowS CrLf
        mov  al, byte ptr [si+2]
        cmp  al, 'y'
        je   I_go
        cmp  al, 'Y'
        jne  I_bye
I_go:   push offset I_loop                
        ret                               
I_bye:  ShowS Bye
        ShowS CrLf
        mov  ax, 4C00h
        int  21h

ReadLine:
        push ax bx dx si di               ; cx NE sohranjaetsja: dlina uhodit v CX
        mov  dx, si
        mov  ah, 0Ah
        int  21h
        xor  ch, ch
        mov  cl, byte ptr [si+1]          ; real length: 0Ah does not include CR
        pop  di si dx bx ax
        ret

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
CarN    DW 0
CtxLen  DW 0
FileLen DW 0
CaseF   DW 0
Hits    DW MAXHIT dup(?)
RefHits DW MAXHIT dup(?)
NextArr DB NEXMAX+2 dup(?)
LowBuf  DB 256 dup(?)
LowPat  DB 40 dup(?)
FileBuf DB FILMAX dup(?)
CtxBuf  DB CTXMAX+2 dup(?)
DigBuf  DB 6 dup(?)

CmdBuf  DB 4, 0, 6 dup(?)
TxtBuf  DB 200, 0, 202 dup(?)
PatBuf  DB 40, 0, 42 dup(?)
CasBuf  DB 4, 0, 6 dup(?)
AgnBuf  DB 4, 0, 6 dup(?)

Sp1     DB ' $'
CrLf    DB 13,10,'$'
Ind8    DB '        $'
Caret   DB '^$'
Und1    DB '~$'
Colon   DB ':$'
Ofsh    DB 'ofset=$'
FName   DB 'd:\text.txt',0
HeadI   DB 'KR7_2: poisk obrazca v tekste (interaktivnyj rezhim Find)$'
MenuI   DB 'Istochnik teksta: 1 = vvesti s klaviatury, 2 = fajl d:\text.txt -> $'
AskPat  DB 'Vvedite obrazec: $'
AskTxt  DB 'Vvedite tekst: $'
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
