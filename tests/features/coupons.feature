Feature: Coupons

  Scenario: AC1 - a coupon is still valid on the day it expires
    Given an order of 50.00 euros
    And a 20% coupon that expires on 2027-01-31
    When the invoice is issued on 2027-01-31
    Then the discount is 10.00 euros
    And the total is 40.00 euros

  Scenario: AC2 - an expired coupon is rejected
    Given an order of 50.00 euros
    And a 20% coupon that expires on 2027-01-31
    When the invoice is issued on 2027-02-01
    Then it is rejected because the coupon has expired
    And there is no invoice

  Scenario: AC3 - the volume discount wins when it is larger
    Given an order of 200.00 euros
    And a 5% coupon that expires on 2027-01-31
    When the invoice is issued on 2027-01-31
    Then the discount is 20.00 euros
    And the total is 180.00 euros

  Scenario: AC4 - the coupon wins when it is larger
    Given an order of 200.00 euros
    And a 25% coupon that expires on 2027-01-31
    When the invoice is issued on 2027-01-31
    Then the discount is 50.00 euros
    And the total is 150.00 euros
