.globl main
	.text
main:

	la	t0, bufA
	li	t1, 0
.L1rd_end:
	li	t2, 61440
	bge	t1, t2, .L2rd_chk
	li	a7, 63
	li	a0, 0
	add	a1, t0, t1
	li	a2, 4096
	ecall
	bltz	a0, .L2rd_chk
	beqz	a0, .L2rd_chk
	add	t1, t1, a0
	j	.L1rd_end
.L2rd_chk:

	# 1. Замените все подстроки EEEE на подстроки MMMM

	la	t0, bufA
	la	a6, new_str
	la	t2, bufB
	li	t5, 0
	li	a1, 0
.L4rs_l:
	bge	a1, t1, .L8rs_e
	add	a2, a1, 4
	bgt	a2, t1, .L5rs_nm
	add	a2, t0, a1
	lbu	a3, 0(a2)
	li	a4, 69
	bne	a3, a4, .L5rs_nm
	lbu	a3, 1(a2)
	li	a4, 69
	bne	a3, a4, .L5rs_nm
	lbu	a3, 2(a2)
	li	a4, 69
	bne	a3, a4, .L5rs_nm
	lbu	a3, 3(a2)
	li	a4, 69
	bne	a3, a4, .L5rs_nm
	li	t6, 4
	li	a5, 0
.L6rs_cl:
	bge	a5, t6, .L7rs_ce
	add	a3, a6, a5
	lbu	a3, 0(a3)
	add	a4, t2, t5
	sb	a3, 0(a4)
	addi	t5, t5, 1
	addi	a5, a5, 1
	j	.L6rs_cl
.L7rs_ce:
	addi	a1, a1, 4
	j	.L4rs_l
.L5rs_nm:
	add	a2, t0, a1
	lbu	a3, 0(a2)
	add	a4, t2, t5
	sb	a3, 0(a4)
	addi	t5, t5, 1
	addi	a1, a1, 1
	j	.L4rs_l
.L8rs_e:
	add	t1, t5, x0

	# 2. Перевести все согласные ['B', 'C', 'D', 'F', 'G', 'H', 'J', 'K', 'L', 'M', 'N', 'P', 'Q', 'R', 'S', 'T', 'V', 'W', 'X', 'Z'] в верхний регистр

	la	t0, bufB
	la	t2, tab2
	li	t3, 0
.L10tr_l:
	bge	t3, t1, .L12tr_e
	add	t4, t0, t3
	lbu	t5, 0(t4)
	add	t5, t5, t2
	lbu	t5, 0(t5)
	sb	t5, 0(t4)
	addi	t3, t3, 1
	j	.L10tr_l
.L12tr_e:

	# 3. Замените все цифры в строке остатками их деления на 2

	la	t0, bufB
	la	t2, tab3
	li	t3, 0
.L14tr_l:
	bge	t3, t1, .L16tr_e
	add	t4, t0, t3
	lbu	t5, 0(t4)
	add	t5, t5, t2
	lbu	t5, 0(t5)
	sb	t5, 0(t4)
	addi	t3, t3, 1
	j	.L14tr_l
.L16tr_e:

	# 4. Замените каждый пробел на число символов “_” в исходной строке. Если число больше 9, то укажите его остаток от деления на 10

	la	t0, bufB
	li	t2, 0
	li	t3, 0
.L17us_cl:
	bge	t3, t1, .L21us_ce
	add	t4, t0, t3
	lbu	t5, 0(t4)
	li	t6, 95
	beq	t5, t6, .L19us_inc
	j	.L20us_nx
.L19us_inc:
	addi	t2, t2, 1
.L20us_nx:
	addi	t3, t3, 1
	j	.L17us_cl
.L21us_ce:
	li	t6, 9
	ble	t2, t6, .L23us_me
	li	t6, 10
.L22us_ml:
	blt	t2, t6, .L23us_me
	sub	t2, t2, t6
	j	.L22us_ml
.L23us_me:
	# t2 = значение 0..14 -> десятичная запись в rep_buf, len в t3, ptr в t4
	li	t3, 1
	la	t4, rep_buf
	addi	t4, t4, 1
	li	t5, 10
	bge	t2, t5, .L24us_two
	# однозначное: одна цифра в rep_buf+1
	li	t5, 48
	add	t5, t5, t2
	sb	t5, 0(t4)
	j	.L25us_have
.L24us_two:
	# двузначное: десятки ('1') в rep_buf+0, единицы в rep_buf+1
	addi	t4, t4, -1
	li	t5, 49
	sb	t5, 0(t4)
	li	t5, 10
	sub	t2, t2, t5
	li	t5, 48
	add	t5, t5, t2
	sb	t5, 1(t4)
	li	t3, 2
.L25us_have:
	la	t2, bufA
	li	t5, 0
	li	a1, 0
.L26us_pl:
	bge	a1, t1, .L32us_pe
	add	a2, t0, a1
	lbu	a3, 0(a2)
	li	a4, 32
	bne	a3, a4, .L30us_nsp
	li	a5, 0
.L28us_cl:
	bge	a5, t3, .L29us_cend
	add	a2, t4, a5
	lbu	a3, 0(a2)
	add	a2, t2, t5
	sb	a3, 0(a2)
	addi	t5, t5, 1
	addi	a5, a5, 1
	j	.L28us_cl
.L29us_cend:
	j	.L31us_nx
.L30us_nsp:
	add	a2, t2, t5
	sb	a3, 0(a2)
	addi	t5, t5, 1
.L31us_nx:
	addi	a1, a1, 1
	j	.L26us_pl
.L32us_pe:
	add	t1, t5, x0

	# вывод результата в stdout

	la	t0, bufA
	li	t2, 0
.L33wr_l:
	bge	t2, t1, .L34wr_e
	li	a7, 64
	li	a0, 1
	add	a1, t0, t2
	sub	a2, t1, t2
	ecall
	bltz	a0, .L34wr_e
	add	t2, t2, a0
	j	.L33wr_l
.L34wr_e:
	li	a0, 0
	li	a7, 93
	ecall

	.data
	.align 3
rep_buf:
	.space 4
old_str:	.ascii "EEEE"
new_str:	.ascii "MMMM"
tab2:
	.byte 0,1,2,3,4,5,6,7
	.byte 8,9,10,11,12,13,14,15
	.byte 16,17,18,19,20,21,22,23
	.byte 24,25,26,27,28,29,30,31
	.byte 32,33,34,35,36,37,38,39
	.byte 40,41,42,43,44,45,46,47
	.byte 48,49,50,51,52,53,54,55
	.byte 56,57,58,59,60,61,62,63
	.byte 64,65,66,67,68,69,70,71
	.byte 72,73,74,75,76,77,78,79
	.byte 80,81,82,83,84,85,86,87
	.byte 88,89,90,91,92,93,94,95
	.byte 96,97,66,67,68,101,70,71
	.byte 72,105,74,75,76,77,78,111
	.byte 80,81,82,83,84,117,86,87
	.byte 88,121,90,123,124,125,126,127
	.byte 128,129,130,131,132,133,134,135
	.byte 136,137,138,139,140,141,142,143
	.byte 144,145,146,147,148,149,150,151
	.byte 152,153,154,155,156,157,158,159
	.byte 160,161,162,163,164,165,166,167
	.byte 168,169,170,171,172,173,174,175
	.byte 176,177,178,179,180,181,182,183
	.byte 184,185,186,187,188,189,190,191
	.byte 192,193,194,195,196,197,198,199
	.byte 200,201,202,203,204,205,206,207
	.byte 208,209,210,211,212,213,214,215
	.byte 216,217,218,219,220,221,222,223
	.byte 224,225,226,227,228,229,230,231
	.byte 232,233,234,235,236,237,238,239
	.byte 240,241,242,243,244,245,246,247
	.byte 248,249,250,251,252,253,254,255
tab3:
	.byte 0,1,2,3,4,5,6,7
	.byte 8,9,10,11,12,13,14,15
	.byte 16,17,18,19,20,21,22,23
	.byte 24,25,26,27,28,29,30,31
	.byte 32,33,34,35,36,37,38,39
	.byte 40,41,42,43,44,45,46,47
	.byte 48,49,48,49,48,49,48,49
	.byte 48,49,58,59,60,61,62,63
	.byte 64,65,66,67,68,69,70,71
	.byte 72,73,74,75,76,77,78,79
	.byte 80,81,82,83,84,85,86,87
	.byte 88,89,90,91,92,93,94,95
	.byte 96,97,98,99,100,101,102,103
	.byte 104,105,106,107,108,109,110,111
	.byte 112,113,114,115,116,117,118,119
	.byte 120,121,122,123,124,125,126,127
	.byte 128,129,130,131,132,133,134,135
	.byte 136,137,138,139,140,141,142,143
	.byte 144,145,146,147,148,149,150,151
	.byte 152,153,154,155,156,157,158,159
	.byte 160,161,162,163,164,165,166,167
	.byte 168,169,170,171,172,173,174,175
	.byte 176,177,178,179,180,181,182,183
	.byte 184,185,186,187,188,189,190,191
	.byte 192,193,194,195,196,197,198,199
	.byte 200,201,202,203,204,205,206,207
	.byte 208,209,210,211,212,213,214,215
	.byte 216,217,218,219,220,221,222,223
	.byte 224,225,226,227,228,229,230,231
	.byte 232,233,234,235,236,237,238,239
	.byte 240,241,242,243,244,245,246,247
	.byte 248,249,250,251,252,253,254,255
	.bss
	.align 4
bufA:
	.space 65536
bufB:
	.space 65536
