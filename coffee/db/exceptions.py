class NonInitException(Exception):
    def __init__(self, table: str, id: int):
        super().__init__(
            f"Object of type {table} with ID {id} not yet initialised.", table, id
        )
