from .errors import PascalError
from .token import Token, TokenType
from .lexer import Lexer
from .nodes import Assignment, BinOp, Block, Node, Number, UnaryOP, Variable

class Parser():

  def __init__(self):
    self._lexer: Lexer = Lexer()
    self._tokens: list[Token] = []
    self._pos: int = 0
    self._current_token: Token | None = None


  def _tokenize(self, code: str):
    self._lexer.init(code)
    tokens = []
    while True: 
      token = self._lexer.next()
      tokens.append(token)
      if token.type_ == TokenType.EOF:
        return tokens


  def _advance(self):
    if self._pos < len(self._tokens) - 1:
      self._pos += 1
      self._current_token = self._tokens[self._pos]

  def check_token(self, type_: TokenType):
    if self._current_token.type_ != type_:
      expected = "';'" if type_ == TokenType.SEMICOLON else type_.name
      raise PascalError("syntax", f"expected {expected}", self._current_token.pos)
    self._advance()

  def variable(self) -> Variable:
    token = self._current_token
    self.check_token(TokenType.ID)
    return Variable(token)

  def assignment(self) -> Assignment:
    target = self.variable()
    self.check_token(TokenType.ASSIGN)
    return Assignment(target, self.expr())

  def factor(self) -> Node:
    token = self._current_token
    if token.type_ == TokenType.NUMBER:
      self.check_token(TokenType.NUMBER)
      return Number(token)
    if token.type_ == TokenType.ID:
      return self.variable()
    if token.type_ == TokenType.OPERATOR and token.value in ("+", "-"):
      self.check_token(TokenType.OPERATOR)
      return UnaryOP(token, self.factor())
    if token.type_ == TokenType.LPAREN:
      self.check_token(TokenType.LPAREN)
      result = self.expr()
      self.check_token(TokenType.RPAREN)
      return result
    raise PascalError("syntax", "invalid factor", token.pos)

  def block(self) -> Node:
    self.check_token(TokenType.BEGIN)
    statements = []
    end_tokens = (TokenType.END, TokenType.DOT, TokenType.EOF)
    while True:
      token_type = self._current_token.type_
      if token_type == TokenType.BEGIN:
        statements.append(self.block())
      elif token_type != TokenType.SEMICOLON and token_type not in end_tokens:
        statements.append(self.assignment())
      if self._current_token.type_ in end_tokens:
        break
      self.check_token(TokenType.SEMICOLON)
    self.check_token(TokenType.END)
    return Block(statements)

  def term(self) -> Node:
    result = self.factor()
    while (self._current_token.type_ == TokenType.OPERATOR and 
           self._current_token.value in ("*", "/")):
      token = self._current_token
      self.check_token(TokenType.OPERATOR)
      right_pos = self._current_token.pos
      result = BinOp(result, token, self.factor(), right_pos=right_pos)
    return result

  def expr(self) -> Node:
    result = self.term()
    while (self._current_token.type_ == TokenType.OPERATOR and 
           self._current_token.value in ("+", "-")):
      token = self._current_token
      self.check_token(TokenType.OPERATOR)
      result = BinOp(result, token, self.term())
    return result

  def parse(self, code: str) -> Node:
    self._tokens = self._tokenize(code)
    self._pos = 0
    self._current_token = self._tokens[0]
    result = self.block()
    self.check_token(TokenType.DOT)
    if self._current_token.type_ != TokenType.EOF:
      token = self._current_token
      raise PascalError("syntax", f"unexpected token {token.value!r}", token.pos)

    return result
  
