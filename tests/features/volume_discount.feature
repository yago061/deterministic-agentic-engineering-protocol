Feature: Volume discount

  Scenario: AC1 - an order of 100 euros or more gets 10% off
    Given an order of 200.00 euros
    When the invoice is issued
    Then the discount is 20.00 euros
    And the total is 180.00 euros

  Scenario: AC2 - below 100 euros there is no discount
    Given an order of 99.99 euros
    When the invoice is issued
    Then the discount is 0.00 euros
    And the total is 99.99 euros
