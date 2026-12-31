extern int mini_exercise(void);
int twice(int (*cb)(int), int x) { return cb(cb(x)); }
int main(void) {return mini_exercise()!=42;}
