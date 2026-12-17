import 'package:flutter/material.dart';

import 'inventory_screen.dart';
import 'sheet_inventory_screen.dart';

/// Stock tab: sheets (material -> grade -> thickness -> size) first, every other inventory item second.
class StockHomeScreen extends StatelessWidget {
  const StockHomeScreen({super.key});
  @override
  Widget build(BuildContext context) => DefaultTabController(
    length: 2,
    child: Column(
      children: const [
        TabBar(tabs: [Tab(text: 'Sheets'), Tab(text: 'Other items')]),
        Expanded(child: TabBarView(children: [SheetInventoryScreen(), InventoryScreen()])),
      ],
    ),
  );
}
