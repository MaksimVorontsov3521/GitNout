;=============================================================================
; Lab8_3.ASM  -  Laboratornaya rabota N8, punkt 4: tochki ostanova (int3)
;
; Chto demonstriruetsja:
;   1) kod komandy int3 - 0CCh (1 bajt); programma pechataet realnyj bajt
;      svoego koda, to ze samoe pokazyvaet TD v okne dannyh;
;   2) ustanovka otladchika na 3-j vector (int 3 = vektor 03h);
;   3) polnyj mehanizm tochek ostanova: zapomnit zatertyj bajt, zapisat CCh,
;      pri popadanii - vosstanovit bajt, umenshit IP na 1 i prodolzhit;
;   4) po IP-1 opoznaetsja, kakaja tochka ostanova srabotala;
;   5) staticheskaja int 3 v programme ne vosstanavlivaetsja i ne sdvigaet IP.
;
; Sborka:  tasm /zi /dNOWAIT Lab8_3.ASM
;          tlink /v /t Lab8_3
;=============================================================================
        .286
        .MODEL TINY
.CODE
        ORG 100h

Start:
        mov  dx,offset MsgHead
        call PrintStr

;--- 1) kod komandy int3: chitaem realnye bajty koda ------------------------
        mov  dx,offset MsgOp
        call PrintStr
        mov  bx,offset Int3Site
        mov  al,cs:[bx]
        call PrintHexByte
        mov  dx,offset MsgOp2
        call PrintStr
        mov  al,cs:[bx+1]
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

;--- 2) staryj vector 03h i ustanovka svoego ---------------------------------
        mov  ax,3503h
        int  21h
        mov  Old3Ofs,bx
        mov  Old3Seg,es

        mov  ax,2503h
        mov  dx,offset BrkHandler
        int  21h
        mov  dx,offset MsgVec
        call PrintStr

;--- 3) zapominaem zatertye bajty i stavim CCh (mehanizm 1-2) ---------------
        mov  bx,offset Bp1
        mov  al,cs:[bx]
        mov  OrigBp1,al
        mov  byte ptr cs:[bx],0CCh
        mov  bx,offset Bp2
        mov  al,cs:[bx]
        mov  OrigBp2,al
        mov  byte ptr cs:[bx],0CCh

        mov  dx,offset MsgPatch
        call PrintStr
        mov  al,OrigBp1
        call PrintHexByte
        mov  dx,offset MsgPatch2
        call PrintStr
        mov  bx,offset Bp1
        mov  al,cs:[bx]
        call PrintHexByte
        mov  dx,offset MsgPatch3
        call PrintStr
        mov  al,OrigBp2
        call PrintHexByte
        mov  dx,offset MsgPatch4
        call PrintStr
        mov  bx,offset Bp2
        mov  al,cs:[bx]
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

;--- 4) zapusk otlazhivaemoj programmy ---------------------------------------
        xor  ax,ax
        call Debuggee
        mov  ResAX,ax

;--- 5) vernut vector i proverit, chto bajty vosstanovleny -------------------
        mov  ax,2503h
        mov  dx,Old3Ofs
        push Old3Seg
        pop  ds
        int  21h
        push cs
        pop  ds

        mov  dx,offset MsgAfter
        call PrintStr
        mov  bx,offset Bp1
        mov  al,cs:[bx]
        call PrintHexByte
        mov  dx,offset MsgBp2
        call PrintStr
        mov  bx,offset Bp2
        mov  al,cs:[bx]
        call PrintHexByte
        mov  dx,offset MsgEol
        call PrintStr

        mov  dx,offset MsgSum
        call PrintStr
        mov  ax,BreakCount
        call PrintHex16
        mov  dx,offset MsgAxIs
        call PrintStr
        mov  ax,ResAX
        call PrintHex16
        mov  dx,offset MsgCheck
        call PrintStr
        mov  dx,offset MsgDone
        call PrintStr

        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; BrkHandler - obrabotchik int 3 (vektor 03h) = otladchik tochek ostanova
; Kadr: [bp+12]=AX [bp+14]=IP [bp+16]=CS [bp+18]=FLAGS
;-----------------------------------------------------------------------------
BrkHandler:
        push ax
        push bx
        push cx
        push dx
        push si
        push di
        push bp
        mov  bp,sp
        push ds
        mov  ax,cs
        mov  ds,ax

        inc  BreakCount
        cmp  BreakCount,6          ; predel - zashchita ot zaciklivanija
        ja   .Abort

        mov  dx,offset MsgHit
        call PrintStr
        mov  ax,BreakCount
        call PrintHex16
        mov  dx,offset MsgIp
        call PrintStr
        mov  ax,[bp+14]            ; IP = adres POSLE CCh
        call PrintHex16
        mov  dx,offset MsgAx
        call PrintStr
        mov  ax,[bp+12]
        call PrintHex16
        mov  dx,offset MsgAddr
        call PrintStr
        mov  ax,[bp+14]
        dec  ax                    ; adres samoj tochki ostanova = IP-1
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr

        mov  ax,[bp+14]
        dec  ax
        cmp  ax,offset Bp1
        je   .Restore1
        cmp  ax,offset Bp2
        je   .Restore2
        mov  dx,offset MsgStatic   ; staticheskaja int 3 - propuskaem
        call PrintStr
        jmp  .Done

.Restore1:
        mov  bx,offset Bp1
        mov  al,OrigBp1
        mov  cs:[bx],al            ; vernut zatertyj bajt
        dec  word ptr [bp+14]      ; povtorit vosstanovlennuju komandu
        mov  dx,offset MsgRest
        call PrintStr
        jmp  .Done

.Restore2:
        mov  bx,offset Bp2
        mov  al,OrigBp2
        mov  cs:[bx],al
        dec  word ptr [bp+14]
        mov  dx,offset MsgRest
        call PrintStr
        jmp  .Done

.Abort:
        mov  dx,offset MsgAbort
        call PrintStr
        mov  word ptr [bp+14],offset Terminate
.Done:
        pop  ds
        pop  bp
        pop  di
        pop  si
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        iret

Terminate:
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; Otlazhivaemaja programma s Tochkami Ostanova (ToO)
;-----------------------------------------------------------------------------
Debuggee:
        mov  ax,0001h
Bp1:
        nop                        ; -> 0CCh: ToO N1
        add  ax,0010h
Bp2:
        nop                        ; -> 0CCh: ToO N2
        add  ax,0100h
Int3Site:
        int  3                     ; staticheskaja ToO (kod 0CCh)
        add  ax,1000h
        ret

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

PrintHexByte:                      ; AL -> 2 shestnadcaterichnyh cifry
        push ax
        push bx
        push cx
        push dx
        mov  bl,al
        mov  cx,2
.ByteLoop:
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
        loop .ByteLoop
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

BreakCount DW 0
ResAX      DW 0
OrigBp1    DB 0
OrigBp2    DB 0
Old3Ofs    DW 0
Old3Seg    DW 0

MsgHead   DB 13,10,"Breakpoints via int3: vector 03h",13,10,"$"
MsgOp     DB "opcode at Int3Site = $"
MsgOp2    DB "  next byte = $"
MsgVec    DB "vector 03h: handler installed",13,10,"$"
MsgPatch  DB "patch: Bp1 orig=$"
MsgPatch2 DB " now=$"
MsgPatch3 DB "  Bp2 orig=$"
MsgPatch4 DB " now=$"
MsgBp2    DB "  Bp2=$"
MsgEol    DB 13,10,"$"
MsgHit    DB "int3 hit #$"
MsgIp     DB " IP=$"
MsgAx     DB " AX=$"
MsgAddr   DB " BP-addr=$"
MsgRest   DB " -> byte restored, IP-- (continue)",13,10,"$"
MsgStatic DB " -> static int3: no restore, no IP-- (continue)",13,10,"$"
MsgAbort  DB "ABORT: too many breakpoints",13,10,"$"
MsgAfter  DB "after run: Bp1=$"
MsgSum    DB 13,10,"--- summary ---",13,10,"Hits  = $"
MsgAxIs   DB "  AX=$"
MsgCheck  DB 13,10,"Check: 3 hits (2 patched + 1 static), AX=0001+0010+0100+1000=1111",13,10,"$"
MsgDone   DB "DONE",13,10,"$"

        END Start
