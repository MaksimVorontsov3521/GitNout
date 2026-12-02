.globl solution
solution:
	li	t0, 0
	li	t6, 130
	li	t5, 7
	li	t4, 91
loop:
	bge	t0, a2, done
	ld	t1, 64(a1)
	ld	t2, 64(a1)
	ld	a5, 16(a1)
	and	t2, t2, a5
	xor	t1, t1, t2
	ld	t2, 80(a1)
	ld	a5, 88(a1)
	sub	t2, t2, a5
	or	t1, t1, t2
	ld	t2, 0(a1)
	or	t1, t1, t2
	slt	t3, t1, t6
	beqz	t3, L_else
	slli	a3, t0, 3
	add	a3, a3, a1
	beqz	t0, L_then_i0
	ld	a4, -8(a3)
	j	L_then_ok
L_then_i0:
	li	a4, 0
L_then_ok:
	and	a4, a4, t5
	sd	a4, 0(a3)
	j	L_next
L_else:
	slli	a3, t0, 3
	add	a3, a3, a1
	ld	a4, 0(a3)
	add	a4, a4, t4
	sd	a4, 0(a3)
L_next:
	addi	t0, t0, 1
	j	loop
done:
	ret
