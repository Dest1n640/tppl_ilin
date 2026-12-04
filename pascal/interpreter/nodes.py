from .token import Token

class Node:
  pass


class Number(Node):

  def __init__(self, token: Token):
    self.token = token

  def __str__(self):
    return f"Number ({self.token})"


class BinOp(Node):

  def __init__(self, left: Node, op: Token, right: Node):
    self.left = left
    self.op = op
    self.right = right

  def __str__(self):
    return f"BinOp{self.op.value} ({self.left}, {self.right})"


class UnaryOP(Node):
  def __init__(self, op: Token, operand: Node):
    self.op = op
    self.operand = operand

  def __str__(self):
    return f"UnaryOP{self.op.value} ({self.operand})"


class Block(Node):
  def __init__(self, statements: list[Node]):
    self.statements = statements


  def __str__(self):
    return f"Block {self.statements}"
