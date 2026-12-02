.globl solution
solution:
	li	t0, 0
	li	t6, 631
	li	t5, 47
	li	t4, 57
loop:
	bge	t0, a2, done
	ld	t1, 40(a1)
	ld	t2, 40(a1)
	ld	a5, 8(a1)
	add	t2, t2, a5
	ld	a5, 56(a1)
	sub	t2, t2, a5
	ld	a5, 48(a1)
	add	t2, t2, a5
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
