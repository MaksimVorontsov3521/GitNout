; showtime.asm — вывод текущего времени DOS (ЧЧ:ММ:СС)
.model tiny
.code
org 100h
start:
    mov  ah, 2Ch          ; функция DOS: получить время
    int  21h
    ; CH = часы, CL = минуты, DH = секунды

    mov  al, ch
    call print_dec
    mov  dl, ':'
    mov  ah, 02h
    int  21h

    mov  al, cl
    call print_dec
    mov  dl, ':'
    mov  ah, 02h
    int  21h

    mov  al, dh
    call print_dec

    mov  ax, 4C00h
    int  21h

; Печать AL в десятичном виде (00..59)
print_dec:
    aam                   ; AL/10 -> AH=десятки, AL=единицы
    add  ax, 3030h
    push ax
    mov  dl, ah
    mov  ah, 02h
    int  21h
    pop  ax
    mov  dl, al
    mov  ah, 02h
    int  21h
    ret
end start