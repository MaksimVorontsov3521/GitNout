.globl solution
	# lab5_daemon: цикл активного ожидания.
	# s0 = маска кнопок, s1 = ТЕНЬ состояния светодиодов, s2/s3 = счётчики,
	# s4 = base таблицы. Регистры s* сохраняет ABI, поэтому они выживают
	# между вызовами get_button_status/set_led_status/delay.
	# Решение НИКОГДА не выполняет ret: выход только через exit(0) внутри
	# delay(), когда система проверки закончит тестирование.
	.text
solution:
	la	s4, led_table
	li	s1, 0		# все светодиоды выключены (начальное состояние)

.L7top:
	# --- 1. читаем состояние ВСЕХ разрешённых кнопок в маску s0 ---
	li	s0, 0
	li	s2, 0
.L1rd:
	li	t0, 2
	bge	s2, t0, .L2rde
	mv	a0, s2
	jal	ra, get_button_status
	andi	a0, a0, 1		# приводим к 0/1 на случай нестандартного возврата
	sll	a0, a0, s2
	or	s0, s0, a0
	addi	s2, s2, 1
	j	.L1rd
.L2rde:

	# --- 2. цель = таблица[маска кнопок] ---
	slli	t0, s0, 2
	add	t0, s4, t0
	lw	s3, 0(t0)

	# --- 3. зажигаем/гасим ТОЛЬКО отличающиеся светодиоды ---
	# leds пишет только наш поток, поэтому тень надёжна и лишние вызовы
	# set_led_status (дорогой: мьютекс + форматирование лога) пропускаем.
	beq	s3, s1, .L6dif
	li	s2, 0
.L3st:
	li	t0, 2
	bge	s2, t0, .L5ste
	srl	a1, s3, s2
	andi	a1, a1, 1
	srl	t1, s1, s2
	andi	t1, t1, 1
	beq	a1, t1, .L4stn
	mv	a0, s2
	jal	ra, set_led_status
.L4stn:
	addi	s2, s2, 1
	j	.L3st
.L5ste:
.L6dif:
	mv	s1, s3		# тень = целевое состояние

	# --- 4. активное ожидание: delay() же является точкой выхода ---
	jal	ra, delay
	j	.L7top

	.data
	.align 4
led_table:
	.word 2,0,2,3
