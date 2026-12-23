from dataclasses import dataclass, field


@dataclass(frozen=True)
class Camera:
    key: str
    name: str
    path: str
    kind: str = ""


@dataclass
class Control:
    name: str
    kind: str
    low: int
    high: int
    step: int
    default: int
    value: int
    menu: dict[int, str] = field(default_factory=dict)
    flags: str = ""

    @property
    def writable(self) -> bool:
        return not any(
            x in self.flags
            for x in ("inactive", "read-only", "disabled", "grabbed", "write-only")
        ) and (self.kind not in ("menu", "intmenu") or bool(self.menu))

    def valid(self, v: int) -> int:
        if type(v) is not int or (
            self.kind in ("menu", "intmenu") and v not in self.menu
        ):
            raise ValueError(f"Unsupported value for {self.name}")
        v = max(self.low, min(self.high, v))
        return (
            self.low
            + min(
                (v - self.low + self.step // 2) // self.step,
                (self.high - self.low) // self.step,
            )
            * self.step
        )


@dataclass
class Profile:
    name: str
    camera: str
    values: dict[str, int]
