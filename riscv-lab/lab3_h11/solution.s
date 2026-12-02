.globl solution
solution:
	li	t0, 0
	li	t6, 971
	li	t5, 48
	li	t4, 98
loop:
	bge	t0, a2, done
	ld	t1, 32(a1)
	ld	t2, 32(a1)
	add	t1, t1, t2
	ld	t2, 56(a1)
	xor	t1, t1, t2
	slt	t3, t6, t1
	xori	t3, t3, 1
	beqz	t3, L_else
	slli	a3, t0, 3
	add	a3, a3, a1
	beqz	t0, L_then_i0
	ld	a4, -8(a3)
	j	L_then_ok
L_then_i0:
	li	a4, 0
L_then_ok:
	add	a4, a4, t5
	sd	a4, 0(a3)
	j	L_next
L_else:
	slli	a3, t0, 3
	add	a3, a3, a1
	ld	a4, 0(a3)
	sub	a4, a4, t4
	sd	a4, 0(a3)
L_next:
	addi	t0, t0, 1
	j	loop
done:
	ret
