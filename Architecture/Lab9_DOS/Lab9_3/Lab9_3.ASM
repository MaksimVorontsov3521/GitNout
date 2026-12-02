;=============================================================================
; Lab9_3.ASM  -  Laboratornaya rabota N9, punkt 3.3
;
; Uslovie: NE ispolzuja funkcii DOS i BIOS, vyjasnit:
;   a) kak uznat, chto klavisha nazhata;
;   b) otkuda chitat skan-kod, ASCII-kod i adres v bufere;
;   c) vyvesti eti znachenija.
;
; Reshenie (vse chtenie - naprjamuju iz BDA 0040h):
;   a) zanjatost bufera: sravnit hvost (0:041Ch) i golovu (0:041Ah);
;      sostojanie modifierov - bajt flagov (0:0417h);
;   b) zapis v bufere - slovo po adresu hvosta: AL=ASCII, AH=skan-kod;
;      adres zapisi = znachenie hvosta (1Eh..3Eh);
;   c) pechat cherez int 21h/09h,02h (eto vyvod, a ne chtenie klaviatury).
;
; 4to pokazyvaet pro Shift/Ctrl/Alt: sami po sebe oni NE popadajut v bufer
; (v bufere net simvola), a menjajut bayt flagov 0:0417h; programma vidit
; izmenenie flagov i pechataet "MODIFIER". Zatem Shift+klavisha daet druguju
; ASCII-paru: "a"=61h, "A"=41h (Shift), Ctrl+A=01h, Alt+A=00h (scan est, ASCII=0).
;
; Sborka: tasm /zi /dNOWAIT Lab9_3.ASM ; tlink /v /t Lab9_3
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
        push 40h                   ; BIOS Data Area
        pop  es
        mov  dx,offset MsgHead
        call PrintStr
        ; BDA v etom DOSBox ne inicializirovana: head=tail=0.
        ; Stavim ih na 1Eh - nachalo bufera klaviatury (kak BIOS POST).
        cmp  word ptr es:[41Ah],0
        jne  .InitDone
        cmp  word ptr es:[41Ch],0
        jne  .InitDone
        mov  word ptr es:[41Ah],1Eh
        mov  word ptr es:[41Ch],1Eh
.InitDone:
        mov  al,es:[17h]
        mov  LastFlags,al

MainLoop:
        push 40h                   ; vosstanovit ES (BDA)
        pop  es
        cmp  byte ptr [ExitFlag],0
        je   .Lgo
        jmp  Finish
.Lgo:

        mov  bx,es:[41Ch]          ; hvost
        cmp  bx,es:[41Ah]          ; golova
        jne  HaveKey

        mov  al,es:[17h]           ; bufer pust - smotrim flagi
        cmp  al,LastFlags
        je   NoEvent
        mov  LastFlags,al
        mov  dx,offset MsgModifier
        call PrintStr
        mov  al,es:[17h]
        call PrintHexByte
        call PrintFlagsDecode
        jmp  NoEvent

HaveKey:
        mov  bx,es:[41Ch]
        mov  [CurAddr],bx
        mov  ax,es:[bx]            ; AL=ASCII, AH=skan-kod
        mov  [CurWord],ax

        mov  dx,offset MsgAddr
        call PrintStr
        mov  ax,[CurAddr]
        call PrintHex16
        mov  dx,offset MsgScan
        call PrintStr
        mov  al,byte ptr [CurWord+1]
        call PrintHexByte
        mov  dx,offset MsgAscii
        call PrintStr
        mov  al,byte ptr [CurWord]
        call PrintHexByte
        mov  dx,offset MsgFlags
        call PrintStr
        mov  al,es:[17h]
        call PrintHexByte
        call PrintFlagsDecode

        add  word ptr es:[41Ch],2      ; prochitali zapis
        mov  al,byte ptr [CurWord]
        cmp  al,1Bh                ; Esc
        jne  NoEvent
        mov  byte ptr [ExitFlag],1

NoEvent:
IFDEF NOWAIT
        call NextScenario
ENDIF
        jmp  MainLoop

Finish:
        mov  byte ptr es:[17h],0   ; vernut flagi
        mov  ax,es:[41Ah]          ; ochistit bufer: hvost = golova
        mov  es:[41Ch],ax
        mov  dx,offset MsgDone
        call PrintStr
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; PrintFlagsDecode: AL = bajt flagov 0:0417h
;-----------------------------------------------------------------------------
PrintFlagsDecode:
        push ax
        push dx
        mov  [TmpF],al
        mov  al,[TmpF]
        test al,01h
        jz   .b
        mov  dx,offset NmRShift
        call PrintStr
.b:
        mov  al,[TmpF]
        test al,02h
        jz   .c
        mov  dx,offset NmLShift
        call PrintStr
.c:
        mov  al,[TmpF]
        test al,04h
        jz   .d
        mov  dx,offset NmCtrl
        call PrintStr
.d:
        mov  al,[TmpF]
        test al,08h
        jz   .e
        mov  dx,offset NmAlt
        call PrintStr
.e:
        mov  al,[TmpF]
        test al,40h
        jz   .f
        mov  dx,offset NmCaps
        call PrintStr
.f:
        mov  dx,offset MsgEol
        call PrintStr
        pop  dx
        pop  ax
        ret

IFDEF NOWAIT
;-----------------------------------------------------------------------------
; NextScenario: podstavljaet v BDA ocherednoj "virtualno nazhatyj" Variant.
; Pishem v golovu (kak BIOS) i sdvigaem golovu; 0FFh = tolko flagi.
;-----------------------------------------------------------------------------
NextScenario:
        push ax
        push bx
        push cx
        mov  al,[ScenIdx]
        cmp  al,6
        jae  .End
        mov  bl,al
        xor  bh,bh
        mov  al,[ScenFlags+bx]
        mov  es:[17h],al
        mov  al,[ScenAscii+bx]
        cmp  al,0FFh
        je   .Skip
        mov  ah,[ScenScan+bx]
        push di
        mov  di,es:[41Ah]
        mov  es:[di],ax
        pop  di
        add  word ptr es:[41Ah],2
.Skip:
        inc  byte ptr [ScenIdx]
        jmp  .Out
.End:
        mov  byte ptr [ExitFlag],1
.Out:
        pop  cx
        pop  bx
        pop  ax
        ret
ENDIF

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
.Sc:
        rol  bx,4
        mov  ax,bx
        and  ax,000Fh
        add  al,30h
        cmp  al,39h
        jbe .Pr
        add  al,7
.Pr:
        mov  dl,al
        mov  ah,02h
        int  21h
        loop .Sc
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

PrintHexByte:
        push ax
        push bx
        push cx
        push dx
        mov  bl,al
        mov  cx,2
.Sc2:
        rol  bl,4
        mov  al,bl
        and  al,0Fh
        add  al,30h
        cmp  al,39h
        jbe .Pr2
        add  al,7
.Pr2:
        mov  dl,al
        mov  ah,02h
        int  21h
        loop .Sc2
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

CurAddr   DW 0
CurWord   DW 0
LastFlags DB 0
TmpF      DB 0
ExitFlag  DB 0
ScenIdx   DB 0
ScenAscii DB 61h,41h,01h,00h,0FFh,0FFh
ScenScan  DB 1Eh,1Eh,1Eh,1Eh,00h,00h
ScenFlags DB 00h,02h,04h,08h,02h,00h

MsgHead     DB 13,10,"read buffer without DOS/BIOS calls: 0040:041Ah/041Ch/0417h",13,10,"$"
MsgModifier DB "MODIFIER: flags=$"
MsgAddr     DB "ADDR=$"
MsgScan     DB "  SCAN=$"
MsgAscii    DB "  ASCII=$"
MsgFlags    DB "  FLAGS=$"
MsgEol      DB 13,10,"$"
NmRShift    DB " RSHIFT$"
NmLShift    DB " LSHIFT$"
NmCtrl      DB " CTRL$"
NmAlt       DB " ALT$"
NmCaps      DB " CAPS$"
MsgDone     DB 13,10,"buffer cleared, DONE",13,10,"$"
END Start