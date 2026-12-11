"""Help-article texts for Saathi Mart (made-up). Index i -> KB-{i+1:03d}.md"""

KB = [
("Late delivery: what to do",
 "If your order arrives more than 30 minutes after the slot shown in the app, it counts as a late delivery.\n"
 "Check the live ETA in Orders > Track. Late delivery alone does not give a refund; we apologise and add a Rs 50 wallet credit "
 "only when the delay is above 90 minutes. If items are also spoilt, claim them under the damaged-item rules.\n"
 "Keywords: late, delay, ETA, not arrived, slot missed."),
("Delivery slots and ETA",
 "Saathi Mart offers 1-hour slots between 7 AM and 10 PM in Pune. Express (45 minutes) is available for orders under 15 items.\n"
 "The ETA can change because of traffic or rain; the app shows the updated time. Slots can be changed up to 1 hour before the start."),
("Damaged items: how to claim",
 "If an item arrives broken, leaking, crushed or spoilt, write to support within the refund window with your order ID and the item name. "
 "Photos help but are not required for orders under Rs 1,000.\n"
 "The refund window depends on the item type: see KB-004 (perishable) and KB-005 (non-perishable). Refund amounts follow KB-011 and KB-012."),
("Perishable items: 48-hour refund window",
 "Perishable items (milk, curd, vegetables, fruit, bread, eggs, paneer, meat) can be refunded within 48 hours of the delivered time. "
 "The window is counted from delivered_at to the time you contact us. After 48 hours the claim cannot be accepted."),
("Non-perishable items: 7-day refund window",
 "Non-perishable items (rice, atta, oil, detergent, snacks in sealed packs, toiletries) can be refunded within 7 days of delivery. "
 "The days are counted from the delivered time to the time you contact us."),
("Missing items in your order",
 "If an item on your bill is not in the bag, tell us the order ID and the item name. A missing item is refunded like a damaged item, "
 "using the same window (48 hours perishable, 7 days other). The refund is the item price minus its share of any coupon."),
("Wrong item delivered",
 "If you received a different product from the one you ordered, report it with the order ID. We refund the item price (minus the coupon share) "
 "within the same window as damaged items, or send the right item free if you prefer a replacement. Keep the wrong item for pickup."),
("Refund status and timelines",
 "Refunds to the original payment method take 3 to 5 working days. Gold members receive an instant refund to the Saathi wallet (see KB-009). "
 "You can see all refunds for an order in Orders > Refunds. Each refund has an ID like R0456 and the amount in rupees."),
("Gold membership benefits",
 "Gold members get free delivery above Rs 199, priority support and an instant refund to the wallet when a claim is accepted. "
 "Instant wallet refunds apply only while the membership is valid on the day of the request (tier_valid_until on or after that day)."),
("Silver and Standard tiers",
 "Silver members get free delivery above Rs 399 and 5% bonus wallet credit. Standard customers pay the normal delivery fee. "
 "Refunds for Silver and Standard customers go back to the original payment method in 3 to 5 working days."),
("Coupons and refunds",
 "When a coupon was used, the discount is shared across all items in proportion to their price. If you claim only some items, "
 "you get the item price minus that item's share of the coupon. Example: coupon Rs 100 on a Rs 1000 basket gives Rs 10 off for a Rs 100 item."),
("Delivery fee and refunds",
 "The delivery fee is refunded only when the whole order is refunded. If only some items are refunded, the delivery fee stays with us. "
 "Whole order means every item in the order was accepted for refund."),
("Refunds above Rs 5,000: escalation",
 "Any claim above Rs 5,000 is sent to a senior support lead for manual review within 24 hours. The customer is told that the case is escalated. "
 "No instant wallet refund is given for escalated claims until the review is complete."),
("Frequent refund requests: review rule",
 "If a customer has already received 3 refunds in the 30 days before the request, the 4th refund request is escalated for review. "
 "This protects customers from fraud and helps us find repeated product problems."),
("How to cancel an order",
 "You can cancel free of charge before the order is packed (status placed). After packing, cancellation is not possible; use the damaged or wrong "
 "item steps after delivery. Cancelled orders are refunded in 3 to 5 working days."),
("Payment failed or charged twice",
 "If money was deducted but the order was not placed, the amount returns automatically in 5 to 7 working days. If you were charged twice, "
 "send both transaction references to support. We accept UPI, debit and credit cards, net banking, the Saathi wallet and cash on delivery."),
("Saathi wallet",
 "The wallet balance can be used on any order and does not expire for 12 months. Wallet credits cannot be moved to a bank account. "
 "Instant refunds for Gold members are added to the wallet immediately."),
("Delivery areas in Pune",
 "We deliver in Pune city: Kothrud, Baner, Aundh, Hinjewadi, Viman Nagar, Kharadi, Hadapsar, Wakad and Shivajinagar (pin codes 411001 to 411061). "
 "We do not deliver outside Pune at present."),
("Cold chain and packaging",
 "Dairy, meat and frozen items travel in insulated bags with ice packs and are packed last. If a cold item arrives warm, report it as a damaged item "
 "within 48 hours (KB-004)."),
("Product substitution policy",
 "If an item is out of stock we may suggest a similar product in the app. You can accept or reject it. Rejected substitutes are not charged."),
("Contact hours and support channels",
 "Support is available in chat and phone every day from 7 AM to 11 PM IST, in English, Hindi and Marathi. Chat replies come within 5 minutes."),
("Order late ho gaya? Kya karein (Hinglish)",
 "Agar aapka order slot ke 30 minute baad aaya hai to wo late delivery hai. App me Orders > Track me live ETA dekhein. "
 "Sirf late hone par refund nahi milta; 90 minute se zyada deri par Rs 50 wallet credit milta hai. Saman kharab ho to KB-003 follow karein."),
("Kharab ya toota saman (Hinglish)",
 "Agar doodh, sabzi ya koi bhi saman kharab, leak ya toota hua aaye to order ID aur item ka naam support ko bhejein. "
 "Perishable saman 48 ghante ke andar aur baaki saman 7 din ke andar refund hota hai (delivered time se count hota hai)."),
("Refund kab milega? (Hinglish)",
 "Refund original payment method me 3 se 5 working din me aata hai. Gold members ko turant wallet me refund milta hai. "
 "Refund ka ID (jaise R0456) aur amount Orders > Refunds me dikhta hai."),
("Galat saman aa gaya (Hinglish)",
 "Agar aapne kuch aur mangaya aur kuch aur aa gaya, to order ID ke saath support ko batayein. Hum item ka paisa (coupon ka hissa hata kar) "
 "wapas karte hain ya sahi item bhej dete hain. Galat item pickup ke liye sambhal ke rakhein."),
("Gold membership kya hai? (Hinglish)",
 "Gold members ko Rs 199 se upar free delivery, priority support aur claim accept hone par turant wallet refund milta hai. "
 "Ye tabhi lagu hai jab membership request ke din valid ho (tier_valid_until us din ya uske baad ho)."),
("Address change after ordering",
 "The delivery address can be changed only before the order is packed. Open Orders > Edit address. After packing, the rider will deliver to the original address."),
("Delivery partner conduct",
 "Our riders are trained to be polite and to hand over the order at the door. To report rude behaviour, send the order ID and a short description to support. "
 "We review every report within 2 working days."),
("Expiry dates and freshness guarantee",
 "Packed food is delivered with at least 60% of its shelf life remaining. If an item is expired or near expiry on delivery, report it as a damaged item "
 "(KB-003) within the refund window."),
("Bulk and large orders",
 "Orders above 40 items or Rs 8,000 are packed in two bags and may take 20 extra minutes. Refund claims above Rs 5,000 follow the escalation rule in KB-013."),
("Data privacy and account deletion",
 "We store your name, phone, address and order history to serve you. You can ask for account deletion by writing to support; it is completed within 15 days. "
 "We never sell personal data."),
("Festival-season delays",
 "During Diwali, Ganesh Chaturthi and other peak days, slots fill early and delays up to 45 minutes are possible. The late delivery rules in KB-001 still apply."),
]
