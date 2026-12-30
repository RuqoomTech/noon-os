// Where the kernel enters a user program: x0 = why (TUserModuleEntryReason or
// TModuleEntryReason), x1 = the thread's creation info, on the stack.

	.text
	.globl	_E32Startup
	.type	_E32Startup, %function
_E32Startup:
	mov		x29, #0					// nobody to return to
	mov		x30, #0
	bl		UserMain				// UserMain(TInt aReason, TAny* aInfo) must not return
	udf		#0
	.size	_E32Startup, . - _E32Startup

	.section .note.GNU-stack, "", %progbits
