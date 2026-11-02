"""Research wrapper for an opportunity-dependent RFQ spending budget."""
import numpy as np
from round4.strategies.harsh_r4_v1 import Dealer as Parent


class ActivityDealer(Parent):
    def __init__(self,activity_power=2.,**kwargs):
        super().__init__(**kwargs)
        self.activity_power=activity_power

    def quote(self,orders,market,portfolio):
        fraction=self.spend_fraction
        try:
            if self._observe(market):
                strength=float(np.median(abs(self.fair[30:]-self.p[30:])/np.sqrt(np.maximum(1e-8,self.gap_var[30:]))))
                self.spend_fraction*=min(1.,(strength/.4)**self.activity_power)
            return super().quote(orders,market,portfolio)
        finally:
            self.spend_fraction=fraction
