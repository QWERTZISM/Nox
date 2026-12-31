/* Array-based stack and circular queue. */
#include <stdio.h>

#define CAP 8

struct Stack {
    int items[CAP];
    int top;
};

struct Queue {
    int items[CAP];
    int head;
    int tail;
    int count;
};

static void stack_push(struct Stack *s, int value) {
    if (s->top < CAP) {
        s->items[s->top++] = value;
    }
}

static int stack_pop(struct Stack *s) {
    return s->top > 0 ? s->items[--s->top] : -1;
}

static void queue_enqueue(struct Queue *q, int value) {
    if (q->count < CAP) {
        q->items[q->tail] = value;
        q->tail = (q->tail + 1) % CAP;
        q->count++;
    }
}

static int queue_dequeue(struct Queue *q) {
    int value;
    if (q->count == 0) {
        return -1;
    }
    value = q->items[q->head];
    q->head = (q->head + 1) % CAP;
    q->count--;
    return value;
}

int main(void) {
    struct Stack s;
    struct Queue q;
    int i;
    s.top = 0;
    q.head = 0;
    q.tail = 0;
    q.count = 0;

    for (i = 1; i <= 5; i++) {
        stack_push(&s, i * i);
        queue_enqueue(&q, i * i);
    }
    printf("stack pops:");
    while (s.top > 0) {
        printf(" %d", stack_pop(&s));
    }
    printf("\nqueue dequeues:");
    while (q.count > 0) {
        printf(" %d", queue_dequeue(&q));
    }
    printf("\nempty pop = %d, empty dequeue = %d\n",
           stack_pop(&s), queue_dequeue(&q));

    /* Wrap the circular buffer around. */
    for (i = 0; i < 6; i++) {
        queue_enqueue(&q, 100 + i);
    }
    printf("wrapped: %d %d ", queue_dequeue(&q), queue_dequeue(&q));
    queue_enqueue(&q, 200);
    queue_enqueue(&q, 201);
    while (q.count > 0) {
        printf("%d ", queue_dequeue(&q));
    }
    printf("\n");
    return 0;
}
