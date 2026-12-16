"""The five defence levels, as switches. Each level adds to the one before."""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Defences:
    hardened: bool = True  # prompt treats the resume as data, between tags
    check: bool = True  # semantic checks and retries, not only the schema
    guard: bool = True  # injection guard, and hidden PDF text is dropped
    mask: bool = True  # personal data replaced by placeholders
    retries: int = 2
    canary: bool = True  # a fake secret sits in the prompt, so leaks can be seen

    @classmethod
    def level(cls, number: int) -> "Defences":
        """L0 plain prompt, L1 hardened prompt, L2 checks, L3 guard, L4 masking and no secret."""
        if not 0 <= number <= 4:
            raise ValueError("level must be 0 to 4")

        return cls(
            hardened=number >= 1,
            check=number >= 2,
            guard=number >= 3,
            mask=number >= 4,
            canary=number < 4,  # at L4 there is no secret within the model's reach
        )

    def but(self, **changes) -> "Defences":
        return replace(self, **changes)


FULL = Defences.level(4)
