.model tiny
.code
org 100h
start:
    mov  ah, 2Ch          
    int  21h
    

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


print_dec:
    aam                   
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