;=============================================================================
; KR7 (kontrolnaya rabota 7). Podmena klavish i zamedlenie chasov.
;
; 1) Perehvat INT 09h: skan-kod A (1Eh) zamenjaetsja na B (30h) VNUTRI odnogo
;    vyzova preryvanija: slovo (scan<<8|ascii) vstavljaetsja v kolco BIOS samo,
;    poetomu INT 16h vidit nastojashhij skan-kod 30h. Otpuskanie 9Eh i 0B0h
;    pogloshhajutsja.
; 2) Perehvat INT 08h: 99 tikov iz 100 gasjatsja (s EOI), kazhdyj 100-j
;    peredaetsja staromu obrabotchiku -> sistemnye chasy idut v 100 raz
;    medlennee. PIT ne pereprogrammiruetsja.
;
; Rezhimy: /dNOWAIT - avtoproverka (vektory vosstanavlivajutsja, vyhod 4Ch),
;          bez nego  - rezidentnaja programma (INT 21h/31h).
; SBORKA: tasm /zi /dNOWAIT kr7.asm ; tlink /v /t kr7
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
IFDEF NOWAIT
        jmp  AutoRun
ELSE
        jmp  Interact
ENDIF

;-----------------------------------------------------------------------------
; SubCore: jadro podmeny. Vhod: AL = skan-kod, DS = 0040h.
; Vyhod: CF=1 - sobytie obrabotano (slovo vstavleno ili pogloshheno),
;        CF=0 - chuzhaja klavisha, peredat BIOS.
; DOS ne vyzyvaet, ne pechataet - bezopasno iz preryvanija.
;-----------------------------------------------------------------------------
SubCore:
        cmp  al,1Eh                ; nazhata A
        jne  .scNotA
        mov  al,30h                ; -> B
        jmp  .scMakeB
.scNotA:
        cmp  al,9Eh                ; otpuskanie A
        jne  .scNotRelA
        stc
        ret
.scNotRelA:
        cmp  al,30h                ; nazhata B (v tom chisle nasha)
        jne  .scNotB
.scMakeB:
        call BuildWord             ; AX = 30xx po flagam
        call RingPut               ; vstavit v kolco BIOS
        stc
        ret
.scNotB:
        cmp  al,0B0h               ; otpuskanie B
        jne  .scForeign
        stc
        ret
.scForeign:
        clc
        ret

;-----------------------------------------------------------------------------
; BuildWord: AX = (30h<<8) | ASCII dlya B po flagam 0040:0017h
;-----------------------------------------------------------------------------
BuildWord:
        push bx
        mov  bl,ds:[17h]
        mov  al,62h                ; b
        test bl,08h                ; Alt
        jz   .bwNotAlt
        mov  al,00h
        jmp  .bwDone
.bwNotAlt:
        test bl,04h                ; Ctrl
        jz   .bwNotCtrl
        mov  al,02h
        jmp  .bwDone
.bwNotCtrl:
        mov  ah,bl
        and  ah,41h                ; Shift (01h) XOR Caps (40h)
        cmp  ah,40h
        je   .bwUpper
        cmp  ah,01h
        je   .bwUpper
        jmp  .bwDone
.bwUpper:
        mov  al,42h                ; B
.bwDone:
        mov  ah,30h
        pop  bx
        ret

;-----------------------------------------------------------------------------
; RingPut: vstavit AX v kolco BIOS (head 001Ah, tail 001Ch). DS = 0040h.
; Polnyj bufer - slovo otbrasyvaetsja, ukazateli ne menjajutsja.
;-----------------------------------------------------------------------------
RingPut:
        push bx
        push si
        mov  bx,ds:[1Ch]
        mov  si,bx
        add  si,2
        cmp  si,3Eh
        jb   .rpOk
        mov  si,1Eh
.rpOk:
        cmp  si,ds:[1Ah]
        je   .rpFull
        mov  [bx],ax
        mov  ds:[1Ch],si
.rpFull:
        pop  si
        pop  bx
        ret

;-----------------------------------------------------------------------------
; New09: obrabotchik IRQ1. Chitaem skan-kod, podmenjaem; svoe - EOI + iret,
; chuzhoe - hvostovoj perehod v BIOS (EOI delaet BIOS).
;-----------------------------------------------------------------------------
New09:
        push ax
        push ds
        mov  ax,40h
        mov  ds,ax
        in   al,60h
        call SubCore
        pop  ds
        jc   .n9Handled
        pop  ax
        jmp  dword ptr cs:[Old09]
.n9Handled:
        mov  al,20h
        out  20h,al                ; EOI: BIOS my ne vyzyvaem
        pop  ax
        iret

;-----------------------------------------------------------------------------
; New08: obrabotchik IRQ0. Prorezhivanie: 1 tik iz 100 - staromu obrabotchiku,
; ostalnye 99 - gasim s objazatelnym EOI.
;-----------------------------------------------------------------------------
New08:
        inc  word ptr cs:[TotalTicks]
        inc  word ptr cs:[EntryCnt]
        cmp  word ptr cs:[EntryCnt],100
        jb   .n8Suppress
        mov  word ptr cs:[EntryCnt],0
        inc  word ptr cs:[PassCnt]
        jmp  dword ptr cs:[Old08]  ; hvost: EOI i schetchik delaet BIOS
.n8Suppress:
        push ax
        mov  al,20h
        out  20h,al                ; EOI objazatelen, inache IRQ0 vstanet
        pop  ax
        iret

;-----------------------------------------------------------------------------
; Rezidentnye dannye obrabotchikov (dolzhny byt do ResidentEnd)
;-----------------------------------------------------------------------------
Old08      DD 0
Old09      DD 0
EntryCnt   DW 0
TotalTicks DW 0
PassCnt    DW 0

;-----------------------------------------------------------------------------
; Install / Restore: obmen vektorami 08h i 09h (CLI vokrug obmena)
;-----------------------------------------------------------------------------
Install:
        cli
        mov  ax,3508h
        int  21h
        mov  word ptr [Old08],bx
        mov  word ptr [Old08+2],es
        mov  ax,3509h
        int  21h
        mov  word ptr [Old09],bx
        mov  word ptr [Old09+2],es
        mov  ax,2508h
        mov  dx,offset New08
        int  21h
        mov  ax,2509h
        mov  dx,offset New09
        int  21h
        sti
        ret

Restore:
        cli
        mov  ax,2508h
        mov  dx,word ptr [Old08]
        push word ptr [Old08+2]
        pop  ds
        int  21h
        push cs
        pop  ds
        mov  ax,2509h
        mov  dx,word ptr [Old09]
        push word ptr [Old09+2]
        pop  ds
        int  21h
        push cs
        pop  ds
        sti
        ret

ResidentEnd:

;=============================================================================
; Nerezidentnaja chast
;=============================================================================
IFDEF NOWAIT

;-----------------------------------------------------------------------------
; AutoRun: polnyj avtoprognon. Vektory vosstanavlivajutsja, vyhod 4Ch.
;-----------------------------------------------------------------------------
AutoRun:
        mov  dx,offset M_Head
        call PrintStr
        mov  ax,3508h              ; zapomnit ishodnye vektory dlya T12
        int  21h
        mov  word ptr [Iv08],bx
        mov  word ptr [Iv08+2],es
        mov  ax,3509h
        int  21h
        mov  word ptr [Iv09],bx
        mov  word ptr [Iv09+2],es
        call Install
        call CheckVectors
        call TestRing
        call TestKey16
        call TestRepeat
        call TestTimer
        call Restore
        call TestIVT
        mov  dx,offset M_Sum
        call PrintStr
        mov  ax,[TotalPass]
        call PrintHex16
        mov  dx,offset M_SumF
        call PrintStr
        mov  ax,[TotalFail]
        call PrintHex16
        mov  dx,offset M_Eol
        call PrintStr
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; CheckVectors: vektory 08h/09h ukazyvajut na nashi obrabotchiki
;-----------------------------------------------------------------------------
CheckVectors:
        mov  dx,offset M_T00
        call PrintStr
        call VecOk
        jc   .cvBad
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        jmp  .cvTwo
.cvBad:
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
.cvTwo:
        mov  ax,3508h
        int  21h
        cmp  bx,offset New08
        jne  .cvV2bad
        mov  dx,offset M_T00b
        call PrintStr
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        jmp  .cvEnd
.cvV2bad:
        mov  dx,offset M_T00b
        call PrintStr
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
.cvEnd:
        mov  dx,offset M_Eol
        call PrintStr
        ret

VecOk:
        mov  ax,3509h
        int  21h
        cmp  bx,offset New09
        jne  .voNo
        clc
        ret
.voNo:
        stc
        ret

;-----------------------------------------------------------------------------
; RingSnap / RingReset: sohranit i vosstanovit oblast BDA 0017h..003Dh
;-----------------------------------------------------------------------------
RingSnap:
        push ax
        push cx
        push si
        push di
        push ds
        push es
        mov  ax,40h
        mov  ds,ax
        mov  si,17h
        push cs
        pop  es
        mov  di,offset RingSave
        mov  cx,39
        cld
        rep  movsb
        pop  es
        pop  ds
        pop  di
        pop  si
        pop  cx
        pop  ax
        ret

RingReset:
        push ax
        push cx
        push si
        push di
        push ds
        push es
        push cs
        pop  ds
        mov  si,offset RingSave
        push 40h
        pop  es
        mov  di,17h
        mov  cx,39
        cld
        rep  movsb
        pop  es
        pop  ds
        pop  di
        pop  si
        pop  cx
        pop  ax
        ret

;-----------------------------------------------------------------------------
; RunTest: odin test jadra po parametram T*; pechataet Tnn PASS/FAIL i fakt
;-----------------------------------------------------------------------------
RunTest:
        push ax
        push bx
        push cx
        push dx
        push si
        push di
        push es
        push ds
        call RingReset
        push cs
        pop  ds
        push 40h
        pop  es
        mov  al,[TFlags]
        mov  es:[17h],al
        mov  ax,[TSetTail]
        or   ax,ax
        jz   .rtNoTail
        mov  es:[1Ch],ax
.rtNoTail:
        mov  ax,[TSetHead]
        or   ax,ax
        jz   .rtNoHead
        mov  es:[1Ah],ax
.rtNoHead:
        mov  ax,es:[1Ch]
        mov  [OldTail],ax
        mov  al,[TSetFull]
        or   al,al
        jz   .rtNoFull
        mov  ax,es:[1Ch]
        add  ax,2
        cmp  ax,3Eh
        jb   .rtFullOk
        mov  ax,1Eh
.rtFullOk:
        mov  es:[1Ah],ax
.rtNoFull:
        mov  al,[TScan]
        push ds
        push 40h
        pop  ds
        call SubCore
        pop  ds
        pushf
        pop  bx
        and  bx,1
        mov  [MeasCF],bl
        mov  si,[OldTail]
        mov  ax,es:[si]
        mov  [MeasWord],ax
        mov  ax,es:[1Ch]
        mov  [NewTail],ax
        mov  al,1
        mov  [TestOK],al
        mov  al,[MeasCF]
        cmp  al,[TExpCF]
        je   .rtCfOk
        mov  byte ptr [TestOK],0
.rtCfOk:
        mov  ax,[TExpW]
        cmp  ax,0FFFFh
        je   .rtWOk
        mov  ax,[MeasWord]
        cmp  ax,[TExpW]
        je   .rtWOk
        mov  byte ptr [TestOK],0
.rtWOk:
        mov  al,[TTailMode]
        or   al,al
        jz   .rtTailOk
        mov  ax,[OldTail]
        cmp  byte ptr [TTailMode],1
        jne  .rtTailCmp
        add  ax,2
        cmp  ax,3Eh
        jb   .rtTailCmp
        mov  ax,1Eh
.rtTailCmp:
        cmp  ax,[NewTail]
        je   .rtTailOk
        mov  byte ptr [TestOK],0
.rtTailOk:
        mov  dx,[TNam]
        call PrintStr
        cmp  byte ptr [TestOK],1
        jne  .rtFail
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        jmp  .rtDet
.rtFail:
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
.rtDet:
        mov  dx,offset M_W
        call PrintStr
        mov  ax,[MeasWord]
        call PrintHex16
        mov  dx,offset M_Cf
        call PrintStr
        mov  dl,[MeasCF]
        add  dl,30h
        mov  ah,02h
        int  21h
        mov  dx,offset M_Eol
        call PrintStr
        pop  ds
        pop  es
        pop  di
        pop  si
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

;-----------------------------------------------------------------------------
; TestRing: T01..T10 po tablitse TestTab
;-----------------------------------------------------------------------------
TestRing:
        call RingSnap
        mov  si,offset TestTab
        mov  cx,10
.trLoop:
        push cx
        push si
        mov  ax,[si+0]
        mov  [TNam],ax
        mov  al,[si+2]
        mov  [TScan],al
        mov  al,[si+3]
        mov  [TFlags],al
        mov  ax,[si+4]
        mov  [TExpW],ax
        mov  al,[si+6]
        mov  [TExpCF],al
        mov  al,[si+7]
        mov  [TTailMode],al
        mov  ax,[si+8]
        mov  [TSetTail],ax
        mov  al,[si+10]
        mov  [TSetFull],al
        mov  ax,[si+11]
        mov  [TSetHead],ax
        call RunTest
        pop  si
        pop  cx
        add  si,14
        loop .trLoop
        ret

;-----------------------------------------------------------------------------
; TestKey16: posle podmeny INT 16h dolzhen vernut AH=30h (skan-kod B)
;-----------------------------------------------------------------------------
TestKey16:
        call RingReset
        push 40h
        pop  es
        mov  byte ptr es:[17h],0
        mov  al,1Eh
        push ds
        push 40h
        pop  ds
        call SubCore
        pop  ds
        mov  ah,00h
        int  16h
        mov  bx,ax
        mov  dx,offset M_T13
        call PrintStr
        cmp  bx,3062h
        jne  .k16Bad
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        jmp  .k16Show
.k16Bad:
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
.k16Show:
        mov  dx,offset M_Ax
        call PrintStr
        mov  ax,bx
        call PrintHex16
        mov  dx,offset M_Eol
        call PrintStr
        ret

;-----------------------------------------------------------------------------
; TestRepeat: dve podmeny podrjad - v bufore dva slova 3062h (avtopovtor)
;-----------------------------------------------------------------------------
TestRepeat:
        call RingReset
        push 40h
        pop  es
        mov  byte ptr es:[17h],0
        mov  cx,2
.trepIns:
        push cx
        mov  al,1Eh
        push ds
        push 40h
        pop  ds
        call SubCore
        pop  ds
        pop  cx
        loop .trepIns
        mov  ah,00h
        int  16h
        mov  bx,ax
        mov  ah,00h
        int  16h
        mov  si,ax
        mov  dx,offset M_T14
        call PrintStr
        cmp  bx,3062h
        jne  .trepBad
        cmp  si,3062h
        jne  .trepBad
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        jmp  .trepShow
.trepBad:
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
.trepShow:
        mov  dx,offset M_Ax1
        call PrintStr
        mov  ax,bx
        call PrintHex16
        mov  dx,offset M_Ax2
        call PrintStr
        mov  ax,si
        call PrintHex16
        mov  dx,offset M_Eol
        call PrintStr
        ret

;-----------------------------------------------------------------------------
; TestTimer (T11): prorezhivanie. Zhdem 200 tikov: v staryj obrabotchik
; dolzhny projti rovno 2 (1/100). Pechataem takzhe 046Ch i DOS-chasy.
;-----------------------------------------------------------------------------
TestTimer:
        mov  dx,offset M_T11
        call PrintStr
        push 40h
        pop  es
        mov  ax,es:[46Ch]
        mov  [Tick0],ax
        mov  ah,2Ch                ; DOS-chasy: sekundy
        int  21h
        mov  [Sec0],dh
        mov  cx,0FFFFh
.ttOuter:
        mov  dx,0FFFFh
.ttPoll:
        push 40h
        pop  es
        mov  ax,es:[46Ch]
        mov  [Tick1],ax
        mov  ax,[TotalTicks]
        cmp  ax,200
        jae  .ttDone
        dec  dx
        jnz  .ttPoll
        loop .ttOuter
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
        mov  dx,offset M_Eol
        call PrintStr
        ret
.ttDone:
        mov  ah,2Ch
        int  21h
        mov  [Sec1],dh
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        mov  dx,offset M_Tik
        call PrintStr
        mov  ax,[TotalTicks]
        call PrintHex16
        mov  dx,offset M_Pas
        call PrintStr
        mov  ax,[PassCnt]
        call PrintHex16
        mov  dx,offset M_D06
        call PrintStr
        mov  ax,[Tick0]
        call PrintHex16
        mov  dx,offset M_D06b
        call PrintStr
        mov  ax,[Tick1]
        call PrintHex16
        mov  dx,offset M_Dsec
        call PrintStr
        mov  al,[Sec0]
        xor  ah,ah
        call PrintHex16
        mov  dx,offset M_DsecB
        call PrintStr
        mov  al,[Sec1]
        xor  ah,ah
        call PrintHex16
        mov  dx,offset M_Eol
        call PrintStr
        ret

;-----------------------------------------------------------------------------
; TestIVT (T12): posle Restore vektory 08h/09h ravny ishodnym
;-----------------------------------------------------------------------------
TestIVT:
        mov  dx,offset M_T12
        call PrintStr
        mov  ax,3508h
        int  21h
        cmp  bx,word ptr [Iv08]
        jne  .ivBad
        mov  ax,es
        cmp  ax,word ptr [Iv08+2]
        jne  .ivBad
        mov  ax,3509h
        int  21h
        cmp  bx,word ptr [Iv09]
        jne  .ivBad
        mov  ax,es
        cmp  ax,word ptr [Iv09+2]
        jne  .ivBad
        mov  dx,offset M_Pass
        call PrintStr
        call RecPass
        jmp  .ivEnd
.ivBad:
        mov  dx,offset M_Fail
        call PrintStr
        call RecFail
.ivEnd:
        mov  dx,offset M_Eol
        call PrintStr
        ret

ELSE

;-----------------------------------------------------------------------------
; Interact: rezidentnaja versija (chelovek, cherez VS Code)
;-----------------------------------------------------------------------------
Interact:
        mov  dx,offset M_HeadI
        call PrintStr
        call Install
        mov  dx,offset M_Ok09
        call PrintStr
        mov  dx,offset M_Ok08
        call PrintStr
        mov  dx,offset M_How
        call PrintStr
        mov  dx,offset ResidentEnd
        add  dx,15
        shr  dx,4                  ; DX = paragraphy rezidenta
        mov  ax,3100h
        int  21h

ENDIF

;-----------------------------------------------------------------------------
; Pomoshchnye procedury
;-----------------------------------------------------------------------------
PrintStr:
        push ax
        mov  ah,09h
        int  21h
        pop  ax
        ret

PrintHex16:
        push ax
        push bx
        push cx
        push dx
        mov  bx,ax
        mov  cx,4
.phS:
        rol  bx,4
        mov  ax,bx
        and  ax,000Fh
        add  al,30h
        cmp  al,39h
        jbe .phP
        add  al,7
.phP:
        mov  dl,al
        mov  ah,02h
        int  21h
        loop .phS
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret


;-----------------------------------------------------------------------------
; Dannye avtoproverki (nerezidentnye)
;-----------------------------------------------------------------------------
IFDEF NOWAIT
RecPass:
        inc  word ptr [TotalPass]
        ret

RecFail:
        inc  word ptr [TotalFail]
        ret

RingSave   DB 39 DUP(0)
Iv08       DD 0
Iv09       DD 0
Tick0      DW 0
Tick1      DW 0
Sec0       DB 0
Sec1       DB 0
TNam       DW 0
TScan      DB 0
TFlags     DB 0
TSetTail   DW 0
TSetFull   DB 0
TExpW      DW 0
TSetHead   DW 0
TExpCF     DB 0
TTailMode  DB 0
MeasWord   DW 0
MeasCF     DB 0
OldTail    DW 0
NewTail    DW 0
TestOK     DB 1
TotalPass  DW 0
TotalFail  DW 0

; tablica testov: 14 bajt na zapis
;   +0 name, +2 scan, +3 flags, +4 expword, +6 expcf, +7 tailmode,
;   +8 settail, +10 setfull
TestTab:
        DW  offset N01
        DB  1Eh, 00h
        DW  3062h
        DB  1, 1
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N02
        DB  1Eh, 01h
        DW  3042h
        DB  1, 1
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N03
        DB  1Eh, 40h
        DW  3042h
        DB  1, 1
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N04
        DB  1Eh, 41h
        DW  3062h
        DB  1, 1
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N05
        DB  1Eh, 04h
        DW  3002h
        DB  1, 1
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N06
        DB  1Eh, 08h
        DW  3000h
        DB  1, 1
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N07
        DB  9Eh, 00h
        DW  0FFFFh
        DB  1, 2
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N08
        DB  1Fh, 00h
        DW  0FFFFh
        DB  0, 2
        DW  0
        DB  0
        DW  0
        DB  0
        DW  offset N09
        DB  1Eh, 00h
        DW  3062h
        DB  1, 1
        DW  3Ch
        DB  0
        DW  2Eh
        DB  0
        DW  offset N10
        DB  1Eh, 00h
        DW  0FFFFh
        DB  1, 2
        DW  0
        DB  1
        DW  0
        DB  0
ENDIF

;-----------------------------------------------------------------------------
; Soobshhenija (ASCII, odin $ na stroku)
;-----------------------------------------------------------------------------
IFDEF NOWAIT
M_Head   DB "KR7: A->B substitution + clock slowed 100x",13,10,"$"
M_T00    DB "T00 hook: int09 -> New09:$"
M_T00b   DB 13,10,"T00b hook: int08 -> New08:$"
M_Pass   DB " PASS$"
M_Fail   DB " FAIL$"
M_W      DB " w=$"
M_Cf     DB " cf=$"
M_Ax     DB " AX=$"
M_Ax1    DB " AX1=$"
M_Ax2    DB " AX2=$"
M_Tik    DB " ticks=$"
M_Pas    DB " passed=$"
M_D06    DB " 046C0=$"
M_D06b   DB " 046C1=$"
M_Dsec   DB " sec0=$"
M_DsecB  DB " sec1=$"
M_Sum    DB "TESTS passed=$"
M_SumF   DB " failed=$"
M_Eol    DB 13,10,"$"
N01      DB "T01 A,no mods:$"
N02      DB "T02 A+Shift:$"
N03      DB "T03 A+Caps:$"
N04      DB "T04 A+Shift+Caps:$"
N05      DB "T05 A+Ctrl:$"
N06      DB "T06 A+Alt:$"
N07      DB "T07 A release:$"
N08      DB "T08 S (foreign):$"
N09      DB "T09 tail wrap:$"
N10      DB "T10 buffer full:$"
M_T11    DB "T11 timer thinning:$"
M_T12    DB "T12 vectors restored:$"
M_T13    DB "T13 int16 AX=3062:$"
M_T14    DB "T14 autorepeat:$"
ELSE
M_HeadI  DB "KR7: TSR ustanovlen",13,10,"$"
M_Ok09   DB "  INT 09h -> New09: A pechataetsja kak B",13,10,"$"
M_Ok08   DB "  INT 08h -> New08: 99 tikov iz 100 gasjatsja",13,10,"$"
M_How    DB "  Naberte a, Shift+A, s, Enter. Ctrl+Alt+Del - perezagruzka.",13,10,"$"
M_Eol    DB 13,10,"$"
ENDIF

        END Start
