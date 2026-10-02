# Context

- Hypothesis: Changing the exit condition to: "the first close inside the bands, after the breakout" triggers the exit from the position, will reduce P&L variance, meaning that will reduce the losses, but also the extended profits. 
  
- The null hypothesis: Difference between cumulative P&L for exit on close indside the band and close on middle band is zero.
- Alternative hypothesis: Difference between cumulative P&L for exit on close indside the band and close on middle band is grater than zero and significant.



# Task

- Add to the strategy the exit at first close inside the band. Make the exit condition as a configurable parameter, so the user can select, close at middle band, or first close inside the band.

The exit conditions are the following:

## Long Position Exit

$close_{t-1} > TopBand_{t-2} \land close_{t} \leq TopBand_{t-1}$


## Short Position Exit

$close_{t-1} < BottomBand_{t-2} \land close_{t} \geq BottomBand_{t-1}$

# Constraints

- We need to record logs ina different folder to later compare the results we already got with close at the middle band.



