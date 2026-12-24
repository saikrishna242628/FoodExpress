# FoodExpress viva practice

1. **What problem does FoodExpress solve?** It lets customers place food orders and staff process them using the same stored records.

2. **Which part serves the website?** Flask serves the frontend directory and returns index.html at the root.

3. **Why use one origin?** Browser requests can use the same session cookie and avoid cross-origin configuration.

4. **What is a Blueprint?** A group of related Flask routes registered on the application.

5. **Why use an application factory?** Tests can construct separate application instances with their own settings.

6. **What is REST here?** HTTP methods operate on resources such as foods, carts and orders.

7. **What does GET do?** It reads a resource, for example the menu.

8. **What does POST do?** It submits an action such as order placement.

9. **What does PUT do in this project?** It updates fields or sets an item quantity.

10. **What does DELETE do for food?** It switches availability off while retaining the dish.

11. **What is DynamoDB Local?** A local implementation of the DynamoDB API used during development.

12. **What is Boto3?** The Python SDK used for DynamoDB and optional SNS calls.

13. **What is a partition key?** The key DynamoDB uses to locate an item partition. Each table here uses a unique string key.

14. **How is an account identified?** The server hashes the normalized email to produce the existing user ID format.

15. **What prevents duplicate email registration?** A conditional put requires that the user ID be absent.

16. **How are passwords protected?** Werkzeug stores salted scrypt hashes and checks submitted passwords against them.

17. **How does a login persist?** A signed cookie carries a session identifier matched against the user record.

18. **Can a user read signed cookie contents?** Yes. Signing protects integrity, so secrets and password hashes stay out of the cookie.

19. **What does HttpOnly mean?** Client JavaScript cannot read the session cookie through document.cookie.

20. **What is CSRF protection?** A token tied to the session must accompany state-changing requests.

21. **What is authorization?** It checks whether an authenticated user may perform an operation.

22. **How do you create an administrator?** Run the trusted create-admin Flask command with a new email.

23. **What invalidates an earlier login?** A new login replaces the stored session identifier.

24. **Why validate quantities on the server?** A client can send arbitrary inputs outside the UI.

25. **Where is a cart stored?** Inside the Users item as food IDs mapped to quantities.

26. **Why track a cart version?** A concurrent edit must not silently overwrite the latest cart.

27. **How is the total calculated?** Sum current unit prices times quantities and add ₹30 for a nonempty cart.

28. **Why Decimal?** It preserves exact base-ten amounts such as ₹10.10.

29. **What is an order snapshot?** A stored copy of each purchased name, price, quantity and line total.

30. **What is idempotency?** Retrying the same checkout key for the same user returns the first committed order.

31. **What is a transaction?** A set of writes and checks that succeed or fail together.

32. **Why use UserOrdersIndex?** It queries one customer's orders in creation-time order.

33. **Why might history lag?** Global secondary index updates are eventually consistent.

34. **How is pagination handled?** The service follows LastEvaluatedKey until exhausted. The menu then applies page and limit.

35. **When can a customer cancel?** Only while their order is Pending.

36. **How does the UI track delivery?** It fetches status history on opening and on request. The visible order checks for updates every ten seconds until Delivered or Cancelled.

37. **How is revenue defined?** The total of delivered orders marked Collected.

38. **What does COD mean?** Cash on delivery. No online payment is processed.

39. **How do language choices persist?** The browser saves the chosen language locally and loads a central dictionary.

40. **What is pytest used for?** It drives the Flask test client and verifies database effects and access rules.

41. **How are test records isolated?** A dedicated Java process uses an in-memory database on a temporary local port.

42. **What does Playwright verify?** It interacts with the actual browser, including checkout and admin confirmation.

43. **Why use Gunicorn?** It runs Flask as a WSGI service with managed workers.

44. **What does Nginx do?** It terminates HTTPS and proxies traffic to loopback Gunicorn.

45. **What is EC2?** AWS virtual compute intended to host the web service.

46. **Why use an IAM instance role?** It supplies temporary permissions without embedding long-lived AWS keys.

47. **What does SNS publish?** An internal order event identifier and status without customer contact details.

48. **Can an SNS notification fail?** Yes. SDK retries are bounded and failures are logged without undoing the order.

49. **What limits scalability?** Scanning all dishes and reports becomes expensive as the tables grow.

50. **Is AWS deployment proven?** No. Local tests passed and cloud configuration awaits approved deployment and live verification.