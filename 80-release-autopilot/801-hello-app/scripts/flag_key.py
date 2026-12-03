"""Print each flag key that the app's code evaluates, one per line.

prove-setup.sh calls this on the app's server.py in your private repo. The toggle then
follows the code that actually runs, not a name written in the docs.

Release Autopilot writes the gate in different shapes, so this reads the code instead of
searching for text. It finds each `variation()` call and works out its flag key when the
key is:

- a string in the call: `client.variation("settings-page", context, False)`
- a module constant: `client.variation(SETTINGS_PAGE_FLAG, ...)`
- a parameter of the function that makes the call, such as `flag_on(flag_key, user)`.
  Then it reads what each caller passes: `flag_on(SETTINGS_PAGE_FLAG, user)`.

It prints nothing when it can't find a key. The script then stops and says so.
"""

import ast
import sys

EVALUATION_METHODS = {"variation", "variation_detail"}


def string_constant(node):
    """The text of a string literal node, or None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def module_constants(tree):
    """Map each module-level NAME = "text" to its text."""
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        else:
            continue
        if isinstance(target, ast.Name) and string_constant(value) is not None:
            found[target.id] = string_constant(value)
    return found


def callee_name(call):
    """The name a call uses: `flag_on(...)` and `self.flag_on(...)` are both `flag_on`."""
    if isinstance(call.func, ast.Name):
        return call.func.id
    if isinstance(call.func, ast.Attribute):
        return call.func.attr
    return None


def keys_in(tree):
    constants = module_constants(tree)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    keys = set()

    def resolve(arg, function):
        text = string_constant(arg)
        if text is not None:
            return {text}
        if not isinstance(arg, ast.Name):
            return set()
        params = [a.arg for a in function.args.args] if function else []
        if arg.id in params:
            return from_callers(function, params.index(arg.id), arg.id, params[0] == "self")
        return {constants[arg.id]} if arg.id in constants else set()

    def from_callers(function, index, name, is_method):
        """What every caller of `function` passes for the parameter `name`."""
        found = set()
        position = index - 1 if is_method else index
        for call in calls:
            if callee_name(call) != function.name:
                continue
            passed = None
            if 0 <= position < len(call.args):
                passed = call.args[position]
            for keyword in call.keywords:
                if keyword.arg == name:
                    passed = keyword.value
            if passed is not None:
                found |= resolve(passed, None)
        return found

    for function in [None] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        scope = tree if function is None else function
        for call in (n for n in ast.walk(scope) if isinstance(n, ast.Call)):
            if callee_name(call) in EVALUATION_METHODS and call.args:
                keys |= resolve(call.args[0], function)
    return keys


if __name__ == "__main__":
    try:
        with open(sys.argv[1]) as handle:
            tree = ast.parse(handle.read())
    except SyntaxError as error:
        sys.exit(f"cannot parse {sys.argv[1]}: {error}")
    for key in sorted(keys_in(tree)):
        print(key)
