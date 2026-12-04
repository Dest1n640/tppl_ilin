from .errors import PascalError
from .nodes import Assignment, BinOp, Block, Node, Number, UnaryOP, Variable
from .parser import Parser


class NodeVisitor():

  def visit(self, node: Node):
    method_name = f"visit_{type(node).__name__.lower()}"
    visitor = getattr(self, method_name, None)
    if visitor is None:
      raise ValueError(f"no visitor for {type(node).__name__}")
    return visitor(node)


class Interpreter(NodeVisitor):

  def __init__(self):
    self.parser = Parser()
    self._scopes: list[dict[str, int | float]] = []

  def visit_number(self, node: Number) -> int | float:
    text = node.token.value
    return float(text) if "." in text else int(text)

  def visit_binop(self, node: BinOp) -> int | float:
    left = self.visit(node.left)
    right = self.visit(node.right)
    match node.op.value:
      case "+":
        return left + right
      case "-":
        return left - right
      case "*":
        return left * right
      case "/":
        if right == 0:
          raise PascalError("runtime", "division by zero", node.right_pos)
        return left / right
      case _:
        raise ValueError(f"invalide operator {node.op.value!r}")

  def visit_unaryop(self, node: UnaryOP) -> int | float:
    value = self.visit(node.operand)
    if node.op.value == "-":
      return -value
    if node.op.value == "+":
      return +value
    raise ValueError(f"invalid unary operator {node.op.value!r}")

  def visit_variable(self, node: Variable) -> int | float:
    name = node.token.value
    for scope in reversed(self._scopes):
      if name in scope:
        return scope[name]
    raise PascalError("runtime", f"undefined variable {name!r}", node.token.pos)

  def visit_assignment(self, node: Assignment) -> None:
    value = self.visit(node.expression)
    name = node.target.token.value
    for scope in reversed(self._scopes):
      if name in scope:
        scope[name] = value
        return
    self._scopes[-1][name] = value

  def visit_block(self, node: Block) -> dict[str, int | float]:
    scope: dict[str, int | float] = {}
    self._scopes.append(scope)
    try:
      for statement in node.statements:
        self.visit(statement)
    finally:
      self._scopes.pop()
    return scope

  def eval(self, code: str) -> dict[str, int | float]:
    return self.visit(self.parser.parse(code))
