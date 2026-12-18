/* Link the same Linux 6.12 scripts/kconfig objects as conf, not a second parser. */
#include <stdio.h>
#include <string.h>
#include <list.h>
#include "lkc.h"
int main(void)
{
	char name[128];
	int failed = 0;
	conf_parse("Kconfig");
	if (conf_read(".config")) return 2;
	puts("symbol\tvalue\tdefinition\tdirect_dep\tdep_value");
	while (scanf("%127s", name) == 1) {
		struct symbol *s = sym_find(name);
		struct menu *m;
		if (!s || list_empty(&s->menus)) {
			fprintf(stderr, "Missing symbol: %s\n", name);
			return 3;
		}
		const char *v = sym_get_string_value(s);
		printf("%s\t%s\t", name, v);
		list_for_each_entry(m, &s->menus, link)
			printf("%s:%d;", m->filename, m->lineno);
		putchar('\t');
		if (s->dir_dep.expr) expr_fprint(s->dir_dep.expr, stdout);
		else putchar('y');
		tristate dep = expr_calc_value(s->dir_dep.expr);
		printf("\t%c\n", "nmy"[dep]);
		if (strcmp(v,"y") || dep != yes) failed = 1;
	}
	return failed;
}
