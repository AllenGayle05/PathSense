import React from 'react';
import { motion } from 'framer-motion';

/**
 * PageTransition Component
 * Wraps page content to fade in when route changes
 * Provides smooth visual transition between pages
 */
export const PageTransition = ({ children }) => {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      transition={{
        duration: 0.4,
        ease: 'easeInOut',
      }}
    >
      {children}
    </motion.div>
  );
};

export default PageTransition;
