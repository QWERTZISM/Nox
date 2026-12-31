/* Singly linked list via malloc and struct pointers. */
#include <stdio.h>
#include <stdlib.h>

struct Node {
    int value;
    struct Node *next;
};

static struct Node *push_front(struct Node *head, int value) {
    struct Node *node = malloc(sizeof(struct Node));
    if (node == NULL) {
        fprintf(stderr, "out of memory\n");
        exit(1);
    }
    node->value = value;
    node->next = head;
    return node;
}

static int list_sum(const struct Node *head) {
    int sum = 0;
    const struct Node *cur;
    for (cur = head; cur != NULL; cur = cur->next) {
        sum += cur->value;
    }
    return sum;
}

static int list_contains(const struct Node *head, int target) {
    const struct Node *cur;
    for (cur = head; cur != NULL; cur = cur->next) {
        if (cur->value == target) {
            return 1;
        }
    }
    return 0;
}

int main(void) {
    struct Node *head = NULL;
    struct Node *cur;
    int i;

    for (i = 1; i <= 6; i++) {
        head = push_front(head, i * 10);
    }
    printf("list:");
    for (cur = head; cur != NULL; cur = cur->next) {
        printf(" %d", cur->value);
    }
    printf("\nsum = %d\n", list_sum(head));
    printf("contains 30 = %d, contains 35 = %d\n",
           list_contains(head, 30), list_contains(head, 35));

    while (head != NULL) {
        struct Node *next = head->next;
        free(head);
        head = next;
    }
    printf("freed, head is null = %d\n", head == NULL);
    return 0;
}
