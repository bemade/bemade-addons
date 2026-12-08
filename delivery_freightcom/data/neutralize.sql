-- disable the Freightcom connector on database copies: no key, test environment
UPDATE delivery_carrier
   SET freightcom_api_key = NULL,
       prod_environment = false
 WHERE delivery_type = 'freightcom';
