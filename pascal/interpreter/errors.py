class PascalError(Exception):
  def __init__(self, category: str, message: str, pos: int):
    super().__init__(message)
    self.category = category
    self.pos = pos
