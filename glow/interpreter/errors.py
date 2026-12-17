class GlowError(Exception):
  def __init__(self, category: str, message: str, pos: int):
    super().__init__(message)
    self.category = category
    self.pos = pos


class SemanticErrors(GlowError):
  def __init__(self, errors: list[GlowError]):
    first = errors[0]
    super().__init__(first.category, str(first), first.pos)
    self.errors = tuple(errors)
