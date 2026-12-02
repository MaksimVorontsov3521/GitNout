;=============================================================================
; Lab10_2.ASM  -  Laboratornaya rabota N10. Mulzadachnost.
; Punkt 1 (variant po tajmeru): perekljuchenie po kvantu vremeni
;
; Te zhe tri zadachi i te zhe tri staticheskie oblasti konteksta, no
; perekljuchaet sistemnyj tajmer (vektor 1Ch, ~18.2 raza v sekundu). Kazhdyj tik -
; odin kvant vremeni, zadachi idut po krugu (krugovoe planirovanie). Vektor 09h
; ne zamenjaetsja, a dopolnjaetsja cepochkoj: obrabotchik tolko smotrit Esc, a
; zatem peredaet upravlenie BIOS, poetomu klaviatura prodolzhaet rabotat.
; Pod /dNOWAIT - te zhe 12 perekljuchenij i zavershenie.
;
; SBORKA: tasm /zi /dNOWAIT Lab10_2.ASM ; tlink /v /t Lab10_2
;=============================================================================
        .286
        .MODEL TINY
        .CODE
        ORG 100h

CTX_IP  EQU 0
CTX_CS  EQU 2
CTX_FL  EQU 4
CTX_AX  EQU 6
CTX_BX  EQU 8
CTX_CX  EQU 10
CTX_DX  EQU 12
CTX_SI  EQU 14
CTX_DI  EQU 16
CTX_BP  EQU 18
CTX_DS  EQU 20
CTX_ES  EQU 22
CTX_SP  EQU 24
CTX_SS  EQU 26

Start:
        mov  dx,offset MsgHead
        call PrintStr

        mov  ah,34h                ; adres flaga InDOS
        int  21h
        mov  [InDosOff],bx
        mov  [InDosSeg],es

IFDEF NOWAIT
        mov  byte ptr [DispVec],1Ch
ELSE
        mov  byte ptr [DispVec],1Ch
ENDIF
        mov  al,[DispVec]          ; staryj vektor preryvanija
        mov  ah,35h
        int  21h
        mov  word ptr [OldVec],bx
        mov  word ptr [OldVec+2],es
        mov  al,[DispVec]          ; postavit svoj obrabotchik
        mov  ah,25h
        mov  dx,offset Isr
        int  21h
IFNDEF NOWAIT
        mov  ax,3509h              ; 09h - tolko dlja vyhoda po Esc
        int  21h
        mov  word ptr [KBDOld],bx
        mov  word ptr [KBDOld+2],es
        mov  ax,2509h
        mov  dx,offset KbdIsr
        int  21h
ENDIF

        pushf                      ; flagi s IF=1
        pop  ax
        or   ax,0200h
        mov  [InitFlags],ax

        mov  si,offset TaskTab     ; nachalnye konteksty trekh zadach
        mov  di,offset Ctx
        mov  cx,3
.InitTask:
        mov  ax,[si]
        mov  [di+CTX_IP],ax
        mov  ax,[si+2]
        mov  [di+CTX_SP],ax
        mov  ax,cs
        mov  [di+CTX_CS],ax
        mov  [di+CTX_DS],ax
        mov  [di+CTX_ES],ax
        mov  [di+CTX_SS],ax
        mov  ax,[InitFlags]
        mov  [di+CTX_FL],ax
        add  si,4
        add  di,32
        loop .InitTask

        mov  di,offset Ctx+96     ; slot 3: vyhod v AfterTasks
        mov  ax,offset AfterTasks
        mov  [di+CTX_IP],ax
        mov  ax,cs
        mov  [di+CTX_CS],ax
        mov  [di+CTX_SS],ax
        mov  [di+CTX_DS],ax
        mov  [di+CTX_ES],ax
        mov  ax,[InitFlags]
        mov  [di+CTX_FL],ax
        mov  [di+CTX_SP],sp

        cli                        ; zadachi eshhe ne zapushcheny: preryvanija ne perekljuchajut
        mov  byte ptr [Started],1
        mov  word ptr [CurTask],0
        mov  ax,0
        jmp  LoadCtx

;-----------------------------------------------------------------------------
; Isr - obrabotchik preryvanija = perekljuchatel zadach.
; Sohranjaet polnyj kontekst tekushchej zadachi v staticheskij slot,
; zagruzhaet kontekst sledujushchej i uhodit iz preryvanija cherez iret.
;-----------------------------------------------------------------------------
Isr:
        cmp  byte ptr cs:[Started],0
        jne  .Run
        jmp  .Ignore
.Run:
        push ax
        push bx
        push cx
        push dx
        push si
        push di
        push bp
        push ds
        push es
        push cs
        pop  ds
        push ax                    ; EOI IRQ0: my ne vozvrashchaemsja v obrabotchik BIOS
        mov  al,20h
        out  20h,al
        pop  ax
        mov  si,[CurTask]          ; slot tekushchej zadachi
        shl  si,5
        add  si,offset Ctx
        pop  ax
        mov  [si+CTX_ES],ax
        pop  ax
        mov  [si+CTX_DS],ax
        pop  ax
        mov  [si+CTX_BP],ax
        pop  ax
        mov  [si+CTX_DI],ax
        pop  ax
        mov  [si+CTX_SI],ax
        pop  ax
        mov  [si+CTX_DX],ax
        pop  ax
        mov  [si+CTX_CX],ax
        pop  ax
        mov  [si+CTX_BX],ax
        pop  ax
        mov  [si+CTX_AX],ax
        pop  ax
        mov  [si+CTX_IP],ax
        pop  ax
        mov  [si+CTX_CS],ax
        pop  ax
        mov  [si+CTX_FL],ax
        mov  [si+CTX_SP],sp        ; SP i SS momenta preryvanija
        mov  ax,ss
        mov  [si+CTX_SS],ax

        push ds                    ; ne perekljuchaemsja, poka DOS zanjat
        push es
        mov  bx,[InDosOff]
        mov  es,[InDosSeg]
        mov  al,es:[bx]
        pop  es
        pop  ds
        test al,al
        jz   .Sched
        mov  ax,[CurTask]
        jmp  .Load
.Sched:
        call NextTask
.Load:
        mov  [CurTask],ax
        jmp  LoadCtx

.Ignore:
IFNDEF NOWAIT
        push ax                    ; EOI: my zamenili obrabotchik 09h
        mov  al,20h
        out  20h,al
        pop  ax
ENDIF
        iret

;-----------------------------------------------------------------------------
; LoadCtx: AX = nomer slota konteksta (0..3); vyhod cherez iret v zadachu
;-----------------------------------------------------------------------------
LoadCtx:
        shl  ax,5
        add  ax,offset Ctx
        mov  si,ax
        cli
        mov  ax,[si+CTX_SS]
        mov  ss,ax
        mov  sp,[si+CTX_SP]
        push word ptr [si+CTX_FL]
        push word ptr [si+CTX_CS]
        push word ptr [si+CTX_IP]
        push word ptr [si+CTX_ES]
        push word ptr [si+CTX_DS]
        push word ptr [si+CTX_BP]
        push word ptr [si+CTX_DI]
        push word ptr [si+CTX_SI]
        push word ptr [si+CTX_DX]
        push word ptr [si+CTX_CX]
        push word ptr [si+CTX_BX]
        push word ptr [si+CTX_AX]
        pop  ax
        pop  bx
        pop  cx
        pop  dx
        pop  si
        pop  di
        pop  bp
        pop  ds
        pop  es
        iret

;-----------------------------------------------------------------------------
; NextTask: vybor sledujushchej zadachi; AX = nomer slota
;-----------------------------------------------------------------------------
NextTask:
        cmp  byte ptr [ExitFlag],0
        jne  .ExitSlot
IFDEF NOWAIT
        cmp  word ptr [SwitchCnt],12
        jb   .Work
        jmp  .ExitSlot
ENDIF
.Work:
        inc  word ptr [SwitchCnt]
        mov  ax,[CurTask]          ; krugovoe planirovanie
        inc  ax
        cmp  ax,3
        jb   .Count
        xor  ax,ax
.Count:
        mov  bx,ax                 ; schet kvanov vybrannoj zadachi
        add  bx,bx
        inc  word ptr [SliceCnt+bx]
        ret
.ExitSlot:
        mov  ax,3
        ret

IFNDEF NOWAIT
;-----------------------------------------------------------------------------
; KbdIsr - cepochka na 09h: tolko vyhod po Esc, dalshe staryj obrabotchik
;-----------------------------------------------------------------------------
KbdIsr:
        push ds
        push cs
        pop  ds
        in   al,60h
        cmp  al,01h
        jne  .Chain
        mov  byte ptr [ExitFlag],1
.Chain:
        pop  ds
        jmp  dword ptr cs:[KBDOld]
ENDIF

;-----------------------------------------------------------------------------
; AfterTasks: szdes upravlenie popadaet posle vyhoda iz zadach
;-----------------------------------------------------------------------------
AfterTasks:
        mov  al,[DispVec]          ; vernut staryj vektor
        mov  ah,25h
        mov  dx,word ptr [OldVec]
        push word ptr [OldVec+2]
        pop  ds
        int  21h
        push cs
        pop  ds
IFNDEF NOWAIT
        mov  ax,2509h
        mov  dx,word ptr [KBDOld]
        push word ptr [KBDOld+2]
        pop  ds
        int  21h
        push cs
        pop  ds
ENDIF
        mov  dx,offset MsgSummary
        call PrintStr
        mov  dx,offset MsgSwitch
        call PrintStr
        mov  ax,[SwitchCnt]
        call PrintHex16
        mov  dx,offset MsgEol
        call PrintStr

        mov  si,offset SliceCnt
        mov  cx,3
        mov  bl,31h
.Slices:
        mov  dx,offset MsgSlice
        call PrintStr
        mov  dl,bl
        mov  ah,02h
        int  21h
        mov  dx,offset MsgEq
        call PrintStr
        mov  ax,[si]
        call PrintHex16
        mov  dl,20h
        mov  ah,02h
        int  21h
        add  si,2
        inc  bl
        loop .Slices
        mov  dx,offset MsgEol
        call PrintStr
        mov  dx,offset MsgDone
        call PrintStr
        mov  ax,4C00h
        int  21h

;-----------------------------------------------------------------------------
; Tri zadachi: pechatajut svoj nomer i delajut pauzu
;-----------------------------------------------------------------------------
Delay:                             ; pauza, chtoby vyvod ne byl sploshnym
        mov  bx,004h
.Dl:    mov  cx,0FFFFh
.Di:    loop .Di
        dec  bx
        jnz  .Dl
        ret

Task1:
        cli
        mov  dx,offset MsgT1
        mov  ah,09h
        int  21h
        sti
        call Delay
        jmp  Task1

Task2:
        cli
        mov  dx,offset MsgT2
        mov  ah,09h
        int  21h
        sti
        call Delay
        jmp  Task2

Task3:
        cli
        mov  dx,offset MsgT3
        mov  ah,09h
        int  21h
        sti
        call Delay
        jmp  Task3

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
.S:
        rol  bx,4
        mov  ax,bx
        and  ax,000Fh
        add  al,30h
        cmp  al,39h
        jbe .P
        add  al,7
.P:
        mov  dl,al
        mov  ah,02h
        int  21h
        loop .S
        pop  dx
        pop  cx
        pop  bx
        pop  ax
        ret

;-----------------------------------------------------------------------------
; Dannye
;-----------------------------------------------------------------------------
Ctx        DB 4*32 DUP(0)         ; 3 zadachi + slot vyhoda
CurTask    DW 0
SwitchCnt  DW 0
SliceCnt   DW 0,0,0
InitFlags  DW 0
DispVec    DB 0
OldVec     DD 0
KBDOld     DD 0
InDosOff   DW 0
InDosSeg   DW 0
ExitFlag   DB 0
Started    DB 0
SchedIdx   DW 0
Sched      DB 0,0,0,1,1,2
Stack1     DB 256 DUP(0)
Stack2     DB 256 DUP(0)
Stack3     DB 256 DUP(0)
TaskTab    DW Task1,Stack1+256, Task2,Stack2+256, Task3,Stack3+256

MsgHead    DB 13,10,"3 tasks, context switch by timer (int 1Ch), round-robin",13,10,"$"
MsgT1      DB "1$"
MsgT2      DB "2$"
MsgT3      DB "3$"
MsgSummary DB 13,10,"tasks stopped",13,10,"$"
MsgSwitch  DB "switches=$"
MsgSlice   DB "slices T$"
MsgEq      DB "=$"
MsgEol     DB 13,10,"$"
MsgDone    DB "multitasking ended, DONE",13,10,"$"
        END Start
