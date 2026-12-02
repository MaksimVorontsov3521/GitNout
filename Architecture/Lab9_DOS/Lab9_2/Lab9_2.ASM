;=============================================================================
; Lab9_2.ASM  -  Laboratornaya rabota N9, punkt 3.2
; Analog programmy keyview.com: model bufera klaviatury.
;
; Pokazyvaet: ukazateli golovy i hvosta, adres ocherednoj zapisi v bufere,
; skan-kod i ASCII-kod, zapisannye obrabotchikom BIOS int 09h.
;
; Adresa (vsegda vnutri 0040:001Eh..003Eh):
;   0:041Ah - golova (kuda pishet BIOS), 0:041Ch - hvost (chto schitat),
;   sam bufer - 0:041Eh..0:043Dh, zapis - slovo: AL=ASCII, AH=skan-kod.
; Pustoj bufer: golova == hvost. Chtenie: vzjat slovo po hvostu i sdvinut
; hvost na 2 (tak delaet i BIOS posle vyzova svoego obrabotchika).
;
; Sborka: tasm /zi /dNOWAIT Lab9_2.ASM ; tlink /v /t Lab9_2
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

Start:
        push 40h                   ; segment BIOS Data Area
        pop  es
        mov  dx,offset MsgHead
        call PrintStr
        ; V etom DOSBox BDA ne inicializirovana POST: head=tail=0.
        ; Stavim ukazateli na nachalo bufera 1Eh - tak delaet BIOS POST,
        ; inache zapis popala by v 0040:0000 (polja COM-portov).
        cmp  word ptr es:[41Ah],0
        jne  .InitDone
        cmp  word ptr es:[41Ch],0
        jne  .InitDone
        mov  word ptr es:[41Ah],1Eh
        mov  word ptr es:[41Ch],1Eh
        mov  dx,offset MsgInit
        call PrintStr
.InitDone:
        mov  dx,offset MsgBefore
        call PrintStr
        call ShowPtrs

IFDEF NOWAIT
        ; Samoproverka bez klaviatury: treh zapisej budto by vveli "A", "b", Enter
        mov  ax,1E41h              ; AH=1Eh (A), AL=41h ("A")
        call Inject
        mov  ax,3062h              ; AH=30h (b), AL=62h ("b")
        call Inject
        mov  ax,1C0Dh              ; AH=1Ch (Enter), AL=0Dh (CR)
        call Inject
ENDIF

MainLoop:
        push 40h                   ; vosstanovit ES (BDA)
        pop  es
        mov  bx,es:[41Ch]          ; hvost
        cmp  bx,es:[41Ah]          ; sravnit s golovoj
        je   Empty

        mov  [CurAddr],bx
        mov  ax,es:[bx]            ; AL=ASCII, AH=skan-kod
        mov  [CurWord],ax

        mov  dx,offset MsgAddr
        call PrintStr
        mov  ax,[CurAddr]
        call PrintHex16
        mov  dx,offset MsgScan
        call PrintStr
        mov  al,byte ptr [CurWord+1]        ; AH = skan-kod
        call PrintHexByte
        mov  dx,offset MsgAscii
        call PrintStr
        mov  al,byte ptr [CurWord]          ; AL = ASCII
        call PrintHexByte
        mov  dx,offset MsgChar
        call PrintStr
        mov  al,byte ptr [CurWord]
        cmp  al,20h
        jb   .Dot
        cmp  al,7Eh
        ja   .Dot
        mov  dl,al
        mov  ah,02h
        int  21h
        jmp  .Ptrs
.Dot:
        mov  dl,2Eh                ; "."
        mov  ah,02h
        int  21h
.Ptrs:
        add  word ptr es:[41Ch],2      ; prochitali - sdvinuli hvost
        mov  dx,offset MsgTailNow
        call PrintStr
        call ShowPtrs
        jmp  MainLoop

Empty:
        mov  dx,offset MsgEmpty
        call PrintStr
        mov  dx,offset MsgAfter
        call PrintStr
        call ShowPtrs
        mov  ax,4C00h
        int  21h

Inject:                            ; AX -> bufer (pishem kak BIOS: v golovu)
        push bx
        mov  bx,es:[41Ah]
        mov  es:[bx],ax
        add  word ptr es:[41Ah],2
        pop  bx
        ret

ShowPtrs:                          ; "head=xxxx tail=xxxx"
        push 40h                   ; vosstanovit ES (DOS mog isportit)
        pop  es
        push ax
        push dx
        push es
        pop  ax
        call PrintHex16
        mov  dl,3Ah
        mov  ah,02h
        int  21h
        pop  dx
        pop  ax
        push ax
        push dx
        mov  dx,offset MsgHeadIs
        call PrintStr
        mov  ax,es:[41Ah]
        call PrintHex16
        mov  dx,offset MsgTailIs
        call PrintStr
        mov  ax,es:[41Ch]
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr
        pop  dx
        pop  ax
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
CurAddr  DW 0
CurWord  DW 0
MsgHead   DB 13,10,"keyview: keyboard buffer 0040:001Eh..003Eh",13,10,"$"
MsgInit   DB "BDA pointers were 0 -> set to 001Eh (as BIOS POST does)",13,10,"$"
MsgBefore DB "start: $"
MsgHeadIs DB "head=$"
MsgTailIs DB " tail=$"
MsgAddr   DB "addr=$"
MsgScan   DB "  scan=$"
MsgAscii  DB "  ascii=$"
MsgChar   DB "  char=$"
MsgTailNow DB "  -> tail moved:$"
MsgEmpty  DB 13,10,"buffer EMPTY (head == tail)",13,10,"$"
MsgAfter  DB "end:   $"
MsgEol    DB 13,10,"$"
END Start